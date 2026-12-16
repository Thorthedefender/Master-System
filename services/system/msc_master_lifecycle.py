"""PR37-010: durable, cooperative script lifecycle and bounded request drain.

The existing process lease is the cross-process exclusion boundary. This
journal records only the current generation, not a restart or replay command.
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
            previous = con.execute("SELECT generation,stage FROM master_lifecycle WHERE singleton=1").fetchone()
            self.generation = previous[0] + 1 if previous else 1
            self.recovered_stage = previous[1] if previous and previous[1] != "stopped" else None
            con.execute("""INSERT INTO master_lifecycle VALUES(1,?,?,?,?)
                ON CONFLICT(singleton) DO UPDATE SET generation=excluded.generation,
                entrypoint=excluded.entrypoint,stage=excluded.stage,
                recovered_stage=excluded.recovered_stage""",
                (self.generation, entrypoint, self.stage, self.recovered_stage))

    def _connect(self):
        con = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=.5)
        con.execute("PRAGMA synchronous=FULL")
        return con

    def _transition(self, stage):
        if stage not in _TRANSITIONS.get(self.stage, set()):
            raise RuntimeError("invalid_lifecycle_transition")
        with closing(self._connect()) as con, con:
            changed = con.execute("""UPDATE master_lifecycle SET stage=?
                WHERE singleton=1 AND generation=? AND stage=?""",
                (stage, self.generation, self.stage)).rowcount
            if changed != 1:
                raise RuntimeError("stale_lifecycle_generation")
        self.stage = stage

    def start(self, ready):
        with self.condition:
            self._transition("running" if ready else "degraded")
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

    def begin_drain(self):
        with self.condition:
            self.accepting = False
            self._transition("draining")

    def finish(self, *, worker_stopped, timeout=2.0):
        with self.condition:
            if self.stage != "draining":
                raise RuntimeError("lifecycle_not_draining")
            drained = self.condition.wait_for(lambda: self.active == 0, timeout=timeout)
            self._transition("stopped" if drained and worker_stopped else "interrupted")

    def snapshot(self):
        with self.condition:
            return {"schema": SCHEMA, "entrypoint": self.entrypoint,
                    "generation": self.generation, "stage": self.stage,
                    "recovered_stage": self.recovered_stage, "active_requests": self.active,
                    "accepting_requests": self.accepting, "grants_authority": False,
                    "automatic_replay": False, "drain_is_cooperative": True}


def unmanaged_lifecycle(entrypoint):
    return {"schema": SCHEMA, "entrypoint": entrypoint, "stage": "unmanaged",
            "generation": None, "grants_authority": False}
