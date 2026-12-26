"""PR37-005: cooperative process-local fence for the native cognitive writer.

The existing entrypoint lease excludes competing deployed Master processes.
This fence additionally serializes cycle/feedback and their executive writes
inside that process. It is not a database transaction spanning the fabrics,
an idempotency guarantee, distributed fencing, or an authorization mechanism.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from threading import Lock, get_ident

from services.system.msc_master_runtime_context import current_context

SCHEMA = "MSC-MASTER-WRITE-ARBITRATION-1.0"


class WriteConflict(RuntimeError):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason

    def receipt(self):
        return {"ok": False, "schema": SCHEMA, "error": "write_ownership_conflict",
                "reason": self.reason, "mutation_held": True, "grants_authority": False}


@dataclass
class _State:
    revision: int = 0
    holder: tuple | None = None


class WriterArbiter:
    def __init__(self):
        self._lock = Lock()
        self._states = {}

    def revision(self, scope):
        with self._lock:
            return self._states.setdefault(scope, _State()).revision

    @contextmanager
    def claim(self, scope, run_id, *, expected_revision=None):
        # Same run on a different thread is still a competing writer.
        holder = (get_ident(), run_id)
        with self._lock:
            state = self._states.setdefault(scope, _State())
            if expected_revision is not None and expected_revision != state.revision:
                raise WriteConflict("stale_writer_revision")
            if state.holder is not None and state.holder != holder:
                raise WriteConflict("writer_busy")
            nested = state.holder == holder
            if not nested:
                state.holder = holder
        try:
            yield state.revision
        finally:
            if not nested:
                with self._lock:
                    # Even a failed operation may have committed a native
                    # substep: invalidate old revisions on every exit.
                    state.revision += 1
                    state.holder = None


_ARBITER = WriterArbiter()


def arbitrate_cognitive_write(fn):
    @wraps(fn)
    def guarded(self, *args, **kwargs):
        engine = getattr(self, "cycle_engine", self)
        path = getattr(engine, "db_path", None)
        # In-memory adapters/fixtures have no shared native storage identity.
        scope = ("cognitive", str(Path(path).resolve())) if path is not None else ("adapter", id(engine))
        context = current_context()
        revision = _ARBITER.revision(scope)
        with _ARBITER.claim(scope, context.run_id, expected_revision=revision):
            return fn(self, *args, **kwargs)
    return guarded
