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
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("""CREATE TABLE IF NOT EXISTS master_proxy_config_revision (
                profile TEXT NOT NULL, revision INTEGER NOT NULL,
                limits_json TEXT NOT NULL, parent_revision INTEGER,
                action TEXT NOT NULL, rollback_target INTEGER,
                PRIMARY KEY(profile,revision))""")
            con.execute("""CREATE TABLE IF NOT EXISTS master_proxy_config_active (
                profile TEXT PRIMARY KEY, revision INTEGER NOT NULL,
                FOREIGN KEY(profile,revision) REFERENCES master_proxy_config_revision(profile,revision))""")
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
        return row

    def snapshot(self):
        with closing(self._connect(readonly=True)) as con, con:
            row = self._read(con)
            limits = validated_limits(json.loads(row[1]), self.ceilings)
        return {"schema": SCHEMA, "revision": row[0], "limits": limits,
                "previous_committed_revision": row[2], "action": row[3], "rollback_target": row[4],
                "durable": True, "applies_to_new_proxy_requests": True,
                "last_host_verified_revision": None, "host_acceptance_verified": False, "grants_authority": False}

    def preview(self, patch, *, expected_revision):
        with closing(self._connect(readonly=True)) as con, con:
            row = self._read(con)
            if type(expected_revision) is not int or expected_revision != row[0]:
                raise RolloutConflict("rollout_revision_changed")
            return prepare_preview(json.loads(row[1]), row[0], patch, self.ceilings,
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
            return prepare_preview(json.loads(row[1]), row[0], json.loads(target[0]), self.ceilings,
                                   self.dependencies(), self.startup_identity, now=self.clock,
                                   action="rollback", rollback_target=target_revision)

    def activate(self, preview):
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            row = self._read(con)
            limits = revalidate_preview(preview, row[0], self.ceilings, self.dependencies(),
                                        self.startup_identity, now=self.clock)
            if preview.action == "rollback":
                target = con.execute("SELECT limits_json FROM master_proxy_config_revision WHERE profile=? AND revision=?",
                                     (self.profile,preview.rollback_target)).fetchone()
                if (type(preview.rollback_target) is not int or not 1 <= preview.rollback_target < row[0]
                        or target is None or validated_limits(json.loads(target[0]),self.ceilings) != limits):
                    raise RolloutConflict("rollback_target_changed")
            elif preview.action != "activate" or preview.rollback_target is not None:
                raise ValueError("invalid_rollout_action")
            revision = row[0]+1
            con.execute("INSERT INTO master_proxy_config_revision VALUES(?,?,?,?,?,?)",
                        (self.profile,revision,self._encode(limits),row[0],preview.action,preview.rollback_target))
            changed = con.execute("UPDATE master_proxy_config_active SET revision=? WHERE profile=? AND revision=?",
                                  (revision,self.profile,row[0])).rowcount
            if changed != 1:
                raise RolloutConflict("rollout_compare_and_swap_failed")
        return {"schema": SCHEMA, "revision": revision, "previous_committed_revision": row[0],
                "action": preview.action, "rollback_target": preview.rollback_target,
                "limits": limits, "activation_performed": True, "last_host_verified_revision": None, "host_acceptance_verified": False,
                "grants_authority": False}
