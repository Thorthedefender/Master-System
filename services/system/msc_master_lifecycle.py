"""PR37-010: durable, cooperative script lifecycle and bounded request drain.

The existing process lease is the cross-process exclusion boundary. This
journal records bounded lifecycle receipts, not a restart or replay command.
It lives in the already-owned master.db and never creates another state root.
"""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3
import threading
import time

from services.system.msc_master_ownership import ENTRYPOINTS, owned_path

SCHEMA = "MSC-MASTER-LIFECYCLE-1.0"
JOURNAL_LIMIT = 256
TIMELINE_LIMIT = 32
_READY_REASONS = {"local_schema_access_verified", "local_store_check_timeout",
                  "local_store_check_failed", "required_local_store_unavailable"}
_FAULT_REASONS = {"bind_failed", "startup_failed", "serve_failed", "shutdown_failed"}
LIFECYCLE_PATH = "/api/master/lifecycle"
_TRANSITIONS = {"booting": {"running", "degraded", "draining"},
                "running": {"draining"}, "degraded": {"draining"},
                "draining": {"stopped", "interrupted"}}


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
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("""CREATE TABLE IF NOT EXISTS master_lifecycle (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                generation INTEGER NOT NULL, entrypoint TEXT NOT NULL,
                stage TEXT NOT NULL, recovered_stage TEXT)""")
            con.execute("""CREATE TABLE IF NOT EXISTS master_lifecycle_journal (
                receipt_id INTEGER PRIMARY KEY AUTOINCREMENT,
                generation INTEGER NOT NULL, entrypoint TEXT NOT NULL,
                stage TEXT NOT NULL, reason TEXT NOT NULL,
                recorded_ms INTEGER NOT NULL, active_requests INTEGER NOT NULL,
                recovered_stage TEXT,
                UNIQUE(generation, stage))""")
            previous = con.execute("SELECT generation,stage FROM master_lifecycle WHERE singleton=1").fetchone()
            self.generation = previous[0] + 1 if previous else 1
            self.recovered_stage = previous[1] if previous and previous[1] != "stopped" else None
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

    def _transition(self, stage, reason):
        if stage not in _TRANSITIONS.get(self.stage, set()):
            raise RuntimeError("invalid_lifecycle_transition")
        with closing(self._connect()) as con, con:
            changed = con.execute("""UPDATE master_lifecycle SET stage=?
                WHERE singleton=1 AND generation=? AND stage=?""",
                (stage, self.generation, self.stage)).rowcount
            if changed != 1:
                raise RuntimeError("stale_lifecycle_generation")
            self._receipt(con, stage, reason)
        self.stage = stage

    def start(self, ready, *, reason=None):
        with self.condition:
            # Repeated calls are rejected by the transition fence without a second receipt.
            reason = reason if reason in _READY_REASONS else ("local_ready" if ready else "local_degraded")
            self._transition("running" if ready else "degraded", reason)
            self.accepting = True

    def admit(self):
        with self.condition:
            if not self.accepting:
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
            self.accepting = False
            self._transition("draining", fault if fault in _FAULT_REASONS else "shutdown_requested")

    def finish(self, *, worker_stopped, timeout=2.0, fault=None):
        with self.condition:
            if self.stage != "draining":
                raise RuntimeError("lifecycle_not_draining")
            drained = self.condition.wait_for(lambda: self.active == 0, timeout=timeout)
            if fault in _FAULT_REASONS:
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
                return {"status": "available", "newest_first": True,
                        "receipts": [dict(row) for row in rows[:TIMELINE_LIMIT]],
                        "more_retained": len(rows) > TIMELINE_LIMIT,
                        "retention_limit": JOURNAL_LIMIT, "page_limit": TIMELINE_LIMIT,
                        "complete_history": False}
        except (OSError, sqlite3.Error):
            return {"status": "unavailable", "receipts": [], "more_retained": None,
                    "retention_limit": JOURNAL_LIMIT, "page_limit": TIMELINE_LIMIT,
                    "complete_history": False}

    def snapshot(self):
        with self.condition:
            return {"schema": SCHEMA, "entrypoint": self.entrypoint,
                    "generation": self.generation, "stage": self.stage,
                    "recovered_stage": self.recovered_stage, "active_requests": self.active,
                    "accepting_requests": self.accepting, "grants_authority": False,
                    "automatic_replay": False, "drain_is_cooperative": True,
                    "timeline": self._timeline()}


def unmanaged_lifecycle(entrypoint):
    return {"schema": SCHEMA, "entrypoint": entrypoint, "stage": "unmanaged",
            "generation": None, "grants_authority": False,
            "timeline": {"status": "unmanaged", "receipts": [], "complete_history": False}}
