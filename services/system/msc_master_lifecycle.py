"""PR37-010: durable, cooperative script lifecycle and bounded request drain.

The existing process lease is the cross-process exclusion boundary. This
journal records bounded lifecycle receipts, not a restart or replay command.
It lives in the already-owned master.db and never creates another state root.
"""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3
import math
from types import MappingProxyType
import threading
import time

from services.system.msc_master_ownership import ENTRYPOINTS, owned_path
from services.system.msc_master_startup_migrations import LIFECYCLE, apply_startup_migrations

SCHEMA = "MSC-MASTER-LIFECYCLE-1.0"
JOURNAL_LIMIT = 256
TIMELINE_LIMIT = 32
_READY_REASONS = {"local_schema_access_verified", "local_store_check_timeout",
                  "local_store_check_failed", "required_local_store_unavailable"}
_FAULT_REASONS = {"bind_failed", "startup_failed", "serve_failed", "shutdown_failed"}
LIFECYCLE_PATH = "/api/master/lifecycle"
# Explicit terminal states are never reopened within the same generation.
_TRANSITIONS = MappingProxyType({
    "booting": frozenset({"running", "degraded", "draining"}),
    "running": frozenset({"draining"}),
    "degraded": frozenset({"draining"}),
    "draining": frozenset({"stopped", "interrupted"}),
    "stopped": frozenset(),
    "interrupted": frozenset(),
})
_MAX_GENERATION = 2**63 - 1
MAX_DRAIN_SECONDS = 30.0


def _validate_previous(row):
    if row is None:
        return
    generation, entrypoint, stage, recovered = row
    if (type(generation) is not int or not 1 <= generation < _MAX_GENERATION
            or entrypoint not in ENTRYPOINTS or stage not in _TRANSITIONS
            or (recovered is not None and recovered not in _TRANSITIONS.keys() - {"stopped"})):
        raise RuntimeError("invalid_persisted_lifecycle_state")


def _validate_fault(fault):
    if fault is not None and (type(fault) is not str or fault not in _FAULT_REASONS):
        raise ValueError("invalid_lifecycle_fault")


_RECEIPT_REASONS = MappingProxyType({
    "booting": frozenset({"start_requested","recovered_unclean_generation"}),
    "running": frozenset({"local_ready","local_schema_access_verified"}),
    "degraded": frozenset({"local_degraded"}) | frozenset(_READY_REASONS-{"local_schema_access_verified"}),
    "draining": frozenset({"shutdown_requested"}) | frozenset(_FAULT_REASONS),
    "stopped": frozenset({"clean_shutdown"}),
    "interrupted": frozenset({"request_and_worker_timeout","request_drain_timeout","worker_stop_timeout"}) | frozenset(_FAULT_REASONS),
})


def _typed_receipt(row):
    data=dict(row)
    stage=data.get("stage")
    reason=data.get("reason")
    recovered=data.get("recovered_stage")
    if (type(stage) is not str or type(reason) is not str or reason not in _RECEIPT_REASONS.get(stage,())
            or type(data.get("entrypoint")) is not str or data["entrypoint"] not in ENTRYPOINTS
            or any(type(data.get(f)) is not int or not 0<=data[f]<=_MAX_GENERATION
                   for f in ("receipt_id","generation","recorded_ms","active_requests"))
            or data["receipt_id"]==0 or data["generation"]==0):
        return None
    if stage=="booting":
        if (reason=="start_requested" and recovered is not None) or (
                reason=="recovered_unclean_generation" and recovered not in _TRANSITIONS.keys()-{"stopped"}):
            return None
    elif recovered is not None:
        return None
    return data


def _fault_correlation(projected):
    """Bounded journal-local operation links, not authenticated causal proof.

    A drain fault carried into its terminal interruption is linked only when
    both adjacent typed receipts agree on generation, entrypoint and reason.
    Do not bridge missing/invalid rows or correlate across generations.
    """
    result = {"schema": "MSC-LIFECYCLE-FAULT-CORRELATION-1.0",
              "status": "unavailable" if projected is None else "sampled",
              "root_cause_verified": False, "grants_authority": False,
              "complete_history": False, "operations": None}
    if projected is None:
        return result
    operations = {}
    for i, receipt in enumerate(projected):
        if receipt is None:
            continue
        stage, reason = receipt["stage"], receipt["reason"]
        if not (stage == "interrupted" or
                (stage == "draining" and reason in _FAULT_REASONS)):
            continue
        key = (receipt["generation"], receipt["entrypoint"])
        op = operations.setdefault(key, {
            "generation": key[0], "component": key[1],
            "fault_receipt_ids": [], "parent_links": [],
            "unresolved_parent_receipt_ids": []})
        rid = receipt["receipt_id"]
        op["fault_receipt_ids"].append(rid)
        if stage != "interrupted":
            continue
        parent = projected[i + 1] if i + 1 < len(projected) else None
        if (parent is not None and parent["receipt_id"] == rid - 1
                and (parent["generation"], parent["entrypoint"]) == key
                and parent["stage"] == "draining" and reason in _FAULT_REASONS
                and parent["reason"] == reason):
            op["parent_links"].append({"receipt_id": rid,
                                       "parent_receipt_id": parent["receipt_id"],
                                       "relationship": "matching_recorded_drain_transition"})
        else:
            op["unresolved_parent_receipt_ids"].append(rid)
    result["operations"] = list(operations.values())
    if any(row is None for row in projected):
        result["status"] = "partial"
    return result


# Fixed explanatory review prerequisites, not instructions to run a repair.
_ESCALATION_PREREQUISITES = MappingProxyType({
    "local_degraded": ("independent_readiness_evidence_required",),
    "local_store_check_timeout": ("store_readiness_observation_required",),
    "local_store_check_failed": ("store_integrity_review_required",),
    "required_local_store_unavailable": ("required_store_availability_review_required",),
    "bind_failed": ("local_startup_diagnostic_review_required",),
    "startup_failed": ("local_startup_diagnostic_review_required",),
    "serve_failed": ("service_diagnostic_review_required",),
    "shutdown_failed": ("shutdown_evidence_review_required",),
    "request_and_worker_timeout": ("request_drain_evidence_required", "worker_stop_evidence_required"),
    "request_drain_timeout": ("request_drain_evidence_required",),
    "worker_stop_timeout": ("worker_stop_evidence_required",),
    "recovered_unclean_generation": ("prior_generation_reconciliation_evidence_required",),
})


def _escalation_review(projected):
    """Summarize only typed journal evidence already in the bounded read view.

    A lifecycle transition is not a repair attempt. Historical warnings do not
    establish present availability, successful containment, or an authorized
    recovery operation. No payload, exception text, or executable action.
    """
    report = {"schema": "MSC-LIFECYCLE-ESCALATION-REVIEW-1.0",
              "status": "unavailable" if projected is None else "sampled",
              "complete_history": False, "live_status_verified": False,
              "repair_attempts": None, "recovery_authorized": False,
              "execution_performed": False, "grants_authority": False,
              "operations": None}
    if projected is None:
        return report
    groups = {}
    for row in projected:
        if row is None:
            report["status"] = "partial"
            continue
        key = (row["generation"], row["entrypoint"])
        groups.setdefault(key, []).append(row)
    operations = []
    for (generation, component), rows in groups.items():
        blockers = [row for row in rows if row["reason"] in _ESCALATION_PREREQUISITES]
        if not blockers:
            continue
        newest = rows[0]
        blocker_receipts = [{"receipt_id": row["receipt_id"], "stage": row["stage"],
                             "reason": row["reason"]} for row in blockers]
        prerequisites = sorted({item for row in blockers
                                for item in _ESCALATION_PREREQUISITES[row["reason"]]})
        operations.append({
            "generation": generation, "component": component,
            "latest_sampled_stage": newest["stage"],
            "latest_sampled_receipt_id": newest["receipt_id"],
            "blocker_receipts": blocker_receipts,
            "recorded_lifecycle_steps": [{"receipt_id": row["receipt_id"],
                                          "stage": row["stage"], "reason": row["reason"]}
                                         for row in rows],
            "unverified_prerequisites": prerequisites,
            "review_disposition": "historical_review_required" if newest["stage"] == "stopped"
                                  else "manual_evidence_review_required",
            "repair_attempts": None, "recovery_verified": False,
            "recovery_preview": {"status": "held",
                                 "reason": "independent_owner_review_and_evidence_required",
                                 "selected_action": None},
        })
    report["operations"] = operations
    return report


class LifecycleCoordinator:
    def __init__(self, root, entrypoint):
        if entrypoint not in ENTRYPOINTS:
            raise ValueError("unknown_master_entrypoint")
        self.path = owned_path(Path(root), "server", "master.db")
        self.entrypoint = entrypoint
        self.condition = threading.Condition()
        self.active = 0
        self.accepting = False
        self.stage = "booting"
        self._drain_fault = None
        self._admission_held = False
        apply_startup_migrations(self.path, (LIFECYCLE,))
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            previous = con.execute("SELECT generation,entrypoint,stage,recovered_stage FROM master_lifecycle WHERE singleton=1").fetchone()
            _validate_previous(previous)
            self.generation = previous[0] + 1 if previous else 1
            self.recovered_stage = previous[2] if previous and previous[2] != "stopped" else None
            con.execute("""INSERT INTO master_lifecycle VALUES(1,?,?,?,?)
                ON CONFLICT(singleton) DO UPDATE SET generation=excluded.generation,
                entrypoint=excluded.entrypoint,stage=excluded.stage,
                recovered_stage=excluded.recovered_stage""",
                (self.generation, entrypoint, self.stage, self.recovered_stage))
            self._receipt(con, "booting", "recovered_unclean_generation" if self.recovered_stage else "start_requested")

    def _connect(self):
        con = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=.5)
        con.execute("PRAGMA synchronous=FULL")
        return con

    def _receipt(self, con, stage, reason):
        con.execute("""INSERT INTO master_lifecycle_journal
            (generation, entrypoint, stage, reason, recorded_ms, active_requests, recovered_stage)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (self.generation, self.entrypoint, stage, reason, time.time_ns() // 1_000_000,
             self.active, self.recovered_stage if stage == "booting" else None))
        con.execute("""DELETE FROM master_lifecycle_journal WHERE receipt_id <
            (SELECT receipt_id FROM master_lifecycle_journal ORDER BY receipt_id DESC
             LIMIT 1 OFFSET ?)""", (JOURNAL_LIMIT - 1,))

    def _require_transition(self, stage):
        if stage not in _TRANSITIONS.get(self.stage, ()):
            raise RuntimeError("invalid_lifecycle_transition")

    def _transition(self, stage, reason):
        # All callers hold the condition lock. Validate before touching SQLite;
        # both the singleton and receipt commit or neither does.
        self._require_transition(stage)
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            changed = con.execute("""UPDATE master_lifecycle SET stage=?
                WHERE singleton=1 AND generation=? AND entrypoint=? AND stage=?""",
                (stage, self.generation, self.entrypoint, self.stage)).rowcount
            if changed != 1:
                raise RuntimeError("stale_lifecycle_generation")
            self._receipt(con, stage, reason)
        self.stage = stage
        self.condition.notify_all()

    def start(self, ready, *, reason=None):
        with self.condition:
            if type(ready) is not bool:
                raise ValueError("invalid_lifecycle_readiness")
            if reason is not None:
                if type(reason) is not str or reason not in _READY_REASONS:
                    raise ValueError("invalid_lifecycle_readiness_reason")
                if ready != (reason == "local_schema_access_verified"):
                    raise ValueError("contradictory_lifecycle_readiness")
            reason = reason or ("local_ready" if ready else "local_degraded")
            self._transition("running" if ready else "degraded", reason)
            self.accepting = True

    def admit(self):
        with self.condition:
            if not self.accepting or self._admission_held or self.stage not in {"running", "degraded"}:
                return False
            # The process lease remains the exclusion boundary; this check only
            # fences local admission against drift in the durable singleton.
            # An unavailable or conflicting record is not a healthy generation.
            try:
                with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=.25)) as con:
                    current = con.execute(
                        "SELECT generation,entrypoint,stage,recovered_stage FROM master_lifecycle WHERE singleton=1"
                    ).fetchone()
            except (OSError, sqlite3.Error):
                current = None
            if current != (self.generation, self.entrypoint, self.stage, self.recovered_stage):
                self._admission_held = True
                self.accepting = False
                return False
            self.active += 1
            return True

    def release(self):
        with self.condition:
            if self.active <= 0:
                raise RuntimeError("unbalanced_lifecycle_release")
            self.active -= 1
            self.condition.notify_all()

    def begin_drain(self, *, fault=None):
        with self.condition:
            _validate_fault(fault)
            # Illegal transitions must not change even in-memory admission state.
            self._require_transition("draining")
            try:
                self._transition("draining", fault or "shutdown_requested")
            except (OSError, sqlite3.Error, RuntimeError):
                # A genuine drain persistence failure is not an illegal request:
                # refuse new admissions until a valid drain can be recorded.
                self._admission_held = True
                self.accepting = False
                raise
            self._drain_fault = fault
            self._admission_held = False
            self.accepting = False

    def finish(self, *, worker_stopped, timeout=2.0, fault=None):
        with self.condition:
            if self.stage != "draining":
                raise RuntimeError("lifecycle_not_draining")
            _validate_fault(fault)
            if type(worker_stopped) is not bool:
                raise ValueError("invalid_worker_stop_evidence")
            if (type(timeout) not in (int, float) or not 0 <= timeout <= MAX_DRAIN_SECONDS
                    or not math.isfinite(timeout)):
                raise ValueError("invalid_lifecycle_drain_timeout")
            # Another waiter can finish while this caller releases the lock.
            self.condition.wait_for(lambda: self.active == 0 or self.stage != "draining",
                                    timeout=timeout)
            if self.stage != "draining":
                raise RuntimeError("lifecycle_not_draining")
            drained = self.active == 0
            fault = self._drain_fault or fault
            if fault is not None:
                reason = fault
            elif not drained and not worker_stopped:
                reason = "request_and_worker_timeout"
            elif not drained:
                reason = "request_drain_timeout"
            elif not worker_stopped:
                reason = "worker_stop_timeout"
            else:
                reason = "clean_shutdown"
            self._transition("stopped" if reason == "clean_shutdown" else "interrupted", reason)

    def _timeline(self):
        # Never create or modify a database from an inspection path.
        try:
            with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=.25)) as con:
                con.row_factory = sqlite3.Row
                rows = con.execute("""SELECT receipt_id,generation,entrypoint,stage,reason,
                    recorded_ms,active_requests,recovered_stage FROM master_lifecycle_journal
                    ORDER BY receipt_id DESC LIMIT ?""", (TIMELINE_LIMIT + 1,)).fetchall()
                projected=[_typed_receipt(row) for row in rows[:TIMELINE_LIMIT]]
                invalid=sum(row is None for row in projected)
                return {"status": "partial" if invalid else "available", "newest_first": True,
                        "ordering":"receipt_id_desc_not_wall_clock",
                        "receipts": [row for row in projected if row is not None],
                        "sampled_rows":len(projected),"invalid_sampled_rows":invalid,
                        "fault_correlation": _fault_correlation(projected),
                        "escalation_review": _escalation_review(projected),
                        "more_retained": len(rows) > TIMELINE_LIMIT,
                        "retention_limit": JOURNAL_LIMIT, "page_limit": TIMELINE_LIMIT,
                        "complete_history": False,"live_status_verified":False,
                        "receipt_shape_checked_not_authenticated":True}
        except (OSError, sqlite3.Error):
            return {"status": "unavailable", "receipts": [], "more_retained": None,
                    "fault_correlation": _fault_correlation(None),
                    "escalation_review": _escalation_review(None),
                    "sampled_rows":None,"invalid_sampled_rows":None,"live_status_verified":False,
                    "retention_limit": JOURNAL_LIMIT, "page_limit": TIMELINE_LIMIT,
                    "complete_history": False}

    def snapshot(self):
        with self.condition:
            return {"schema": SCHEMA, "entrypoint": self.entrypoint,
                    "generation": self.generation, "stage": self.stage,
                    "recovered_stage": self.recovered_stage, "active_requests": self.active,
                    "accepting_requests": self.accepting, "admission_held": self._admission_held,
                    "grants_authority": False,
                    "automatic_replay": False, "drain_is_cooperative": True,
                    "timeline": self._timeline()}


def unmanaged_lifecycle(entrypoint):
    return {"schema": SCHEMA, "entrypoint": entrypoint, "stage": "unmanaged",
            "generation": None, "grants_authority": False,
            "timeline": {"status": "unmanaged", "receipts": [], "complete_history": False,
                                 "fault_correlation": _fault_correlation(None),
                                 "escalation_review": _escalation_review(None)}}
