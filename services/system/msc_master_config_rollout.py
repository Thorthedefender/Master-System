"""PR37-024: durable, revision-fenced proxy resource activation.

Only the three numeric resource limits are persisted in Master-owned master.db.
The native maintenance interface is trusted code only; no HTTP write endpoint.
Every new proxy request reads one committed envelope. In-flight requests keep
their previous envelope. Startup settings remain hard ceilings.
"""
from __future__ import annotations

from contextlib import closing
import json
import sqlite3
import time
from types import MappingProxyType

from services.system.msc_config_rollout_preview import (
    KEYS, RolloutConflict, validated_limits, prepare_preview, revalidate_preview)
from services.system.msc_master_ownership import owned_path
from services.system.msc_master_startup_migrations import PROXY, apply_startup_migrations
from services.system.msc_master_record_integrity import strict_object

SCHEMA = "MSC-CONFIG-ROLLOUT-1.0"
ROLLOUT_PATH = "/api/master/configuration-rollout"


class ConfigRolloutStore:
    def __init__(self, root, config, startup_identity, dependencies, *, clock=time.monotonic):
        self.path = owned_path(root, "server", "master.db")
        self.profile = config.entrypoint
        self.startup_identity = startup_identity
        self.ceilings = MappingProxyType(validated_limits(
            {k: config.values[k] for k in KEYS}, config.values))
        self.dependencies = dependencies
        self.clock = clock
        apply_startup_migrations(self.path, (PROXY,))
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            if not con.execute("SELECT 1 FROM master_proxy_config_active WHERE profile=?",
                               (self.profile,)).fetchone():
                if con.execute("SELECT 1 FROM master_proxy_config_revision WHERE profile=? LIMIT 1",
                               (self.profile,)).fetchone():
                    raise RolloutConflict("rollout_active_pointer_missing")
                con.execute("INSERT INTO master_proxy_config_revision VALUES(?,1,?,NULL,'baseline',NULL)",
                            (self.profile, self._encode(self.ceilings)))
                con.execute("INSERT INTO master_proxy_config_active VALUES(?,1)", (self.profile,))

    @staticmethod
    def _encode(values):
        return json.dumps(dict(values), sort_keys=True, separators=(",", ":"), allow_nan=False)

    def _connect(self, readonly=False):
        mode = "ro" if readonly else "rw"
        con = sqlite3.connect(self.path.as_uri()+"?mode="+mode, uri=True, timeout=1)
        con.execute("PRAGMA foreign_keys=ON")
        if not readonly:
            con.execute("PRAGMA synchronous=FULL")
        return con

    def _read(self, con):
        row = con.execute("""SELECT r.revision,r.limits_json,r.parent_revision,r.action,r.rollback_target
            FROM master_proxy_config_active a JOIN master_proxy_config_revision r
            ON r.profile=a.profile AND r.revision=a.revision WHERE a.profile=?""",
            (self.profile,)).fetchone()
        if row is None:
            raise RolloutConflict("rollout_active_revision_missing")
        revision, _, parent, action, target = row
        if (type(revision) is not int or revision < 1
                or (revision == 1 and (parent is not None or action != "baseline" or target is not None))
                or (revision > 1 and (type(parent) is not int or parent != revision-1
                    or action not in {"activate","rollback"}
                    or (action == "activate" and target is not None)
                    or (action == "rollback" and (type(target) is not int or not 1 <= target < revision))))):
            raise RolloutConflict("rollout_revision_integrity_held")
        self._decode_limits(row[1])
        return row

    def _decode_limits(self, raw):
        try:
            return validated_limits(strict_object(raw), self.ceilings)
        except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError):
            raise RolloutConflict("rollout_limits_integrity_held") from None

    def _recovery_record(self, con, row, limits):
        evidence={"schema":"MSC-CONFIG-RECOVERY-RECORD-1.0",
                  "active_revision":row[0],"recorded_parent_revision":row[2],
                  "recorded_rollback_target":row[4],"status":"not_a_recorded_rollback",
                  "target_limits_match":None,"parent_record_observed":None,
                  "actual_host_recovery_verified":False,"grants_authority":False}
        if row[3]!="rollback":
            return evidence
        parent=con.execute("SELECT revision FROM master_proxy_config_revision WHERE profile=? AND revision=?",
                           (self.profile,row[2])).fetchone()
        target=con.execute("SELECT limits_json FROM master_proxy_config_revision WHERE profile=? AND revision=?",
                           (self.profile,row[4])).fetchone()
        match=None
        if target is not None:
            try:
                match=self._decode_limits(target[0])==limits
            except RolloutConflict:
                pass
        return {**evidence,"status":"recorded_target_matches_active" if parent is not None and match is True else "recovery_record_held",
                "target_limits_match":match,"parent_record_observed":parent is not None}

    def snapshot(self):
        with closing(self._connect(readonly=True)) as con, con:
            con.execute("BEGIN")
            row = self._read(con)
            limits = self._decode_limits(row[1])
            recovery_record=self._recovery_record(con,row,limits)
        return {"schema": SCHEMA, "revision": row[0], "limits": limits,
                "recovery_record":recovery_record,
                "previous_committed_revision": row[2], "action": row[3], "rollback_target": row[4],
                "durable": True, "applies_to_new_proxy_requests": True,
                "last_host_verified_revision": None, "host_acceptance_verified": False, "grants_authority": False}

    def preview(self, patch, *, expected_revision):
        with closing(self._connect(readonly=True)) as con, con:
            row = self._read(con)
            if type(expected_revision) is not int or expected_revision != row[0]:
                raise RolloutConflict("rollout_revision_changed")
            return prepare_preview(self._decode_limits(row[1]), row[0], patch, self.ceilings,
                                   self.dependencies(), self.startup_identity, now=self.clock)

    def preview_rollback(self, *, expected_revision, target_revision):
        with closing(self._connect(readonly=True)) as con, con:
            row = self._read(con)
            if type(expected_revision) is not int or expected_revision != row[0]:
                raise RolloutConflict("rollout_revision_changed")
            if type(target_revision) is not int or not 1 <= target_revision < row[0]:
                raise ValueError("invalid_rollback_target")
            target = con.execute("SELECT limits_json FROM master_proxy_config_revision WHERE profile=? AND revision=?",
                                 (self.profile,target_revision)).fetchone()
            if target is None:
                raise RolloutConflict("rollback_target_missing")
            return prepare_preview(self._decode_limits(row[1]), row[0], self._decode_limits(target[0]), self.ceilings,
                                   self.dependencies(), self.startup_identity, now=self.clock,
                                   action="rollback", rollback_target=target_revision)

    def _revision_record(self, con, revision):
        return con.execute("""SELECT revision,limits_json,parent_revision,action,rollback_target
            FROM master_proxy_config_revision WHERE profile=? AND revision=?""",
            (self.profile, revision)).fetchone()

    def _verify_activation_postcondition(self, con, expected, prior, target):
        """Check the requested native row, pointer and relevant prior records.

        This is a bounded local persistence check within the same atomic
        transaction, not verification of peer health or physical recovery.
        """
        try:
            observed = self._read(con)
            if (observed != expected
                    or self._revision_record(con, prior[0]) != prior
                    or (target is not None and self._revision_record(con, target[0]) != target)):
                raise RolloutConflict("rollout_postcondition_held")
        except RolloutConflict:
            raise RolloutConflict("rollout_postcondition_held") from None

    def activate(self, preview):
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            row = self._read(con)
            limits = revalidate_preview(preview, row[0], self.ceilings, self.dependencies(),
                                        self.startup_identity, now=self.clock)
            target = None
            if preview.action == "rollback":
                target = self._revision_record(con, preview.rollback_target)
                if (type(preview.rollback_target) is not int or not 1 <= preview.rollback_target < row[0]
                        or target is None or self._decode_limits(target[1]) != limits):
                    raise RolloutConflict("rollback_target_changed")
            elif preview.action != "activate" or preview.rollback_target is not None:
                raise ValueError("invalid_rollout_action")
            revision = row[0]+1
            expected = (revision, self._encode(limits), row[0], preview.action, preview.rollback_target)
            con.execute("INSERT INTO master_proxy_config_revision VALUES(?,?,?,?,?,?)",
                        (self.profile, *expected))
            changed = con.execute("UPDATE master_proxy_config_active SET revision=? WHERE profile=? AND revision=?",
                                  (revision,self.profile,row[0])).rowcount
            if changed != 1:
                raise RolloutConflict("rollout_compare_and_swap_failed")
            self._verify_activation_postcondition(con, expected, row, target)
        return {"schema": SCHEMA, "revision": revision, "previous_committed_revision": row[0],
                "action": preview.action, "rollback_target": preview.rollback_target,
                "limits": limits, "activation_performed": True, "local_commit_postcondition_verified": True,
                "last_host_verified_revision": None, "host_acceptance_verified": False,
                "grants_authority": False}
