"""PR37-031: bounded per-store observations for composite cognitive reads.

SQLite data_version is comparable only on the same open connection. It is
not a durable revision or global snapshot token. No writer is held across
stores; no automatic retry, reconciliation write or authority is implied.
"""
from __future__ import annotations

from contextlib import ExitStack, closing
from contextvars import ContextVar
from pathlib import Path
import sqlite3
import uuid

from services.system.msc_master_ownership import owned_path, OwnershipError, STORES

SCHEMA = "MSC-CROSS-STORE-SNAPSHOT-1.0"
CORE = ("cognitive-cycles.sqlite3", "memory-fabric.sqlite3", "world-model.sqlite3")
EXECUTIVE = STORES["server_attention_integrated"]
_BLOCKED = ContextVar("msc_snapshot_blocked_stores", default=frozenset())
_COMPONENT_STORE = dict(zip(("brain", "memory_v2", "world_model", "attention", "curiosity", "conflicts", "decisions", "homeostasis", "skills"), CORE + EXECUTIVE))


def store_available(component):
    return _COMPONENT_STORE.get(component) not in _BLOCKED.get()


def partial_read(name, reader, failures):
    if not store_available(name):
        failures.append({"component": name, "reason": "initial_store_observation_unavailable"})
        return None
    try:
        result = reader()
        if not isinstance(result, dict) or (result.get("ok") is False and "_snapshot_read_failures" not in result):
            failures.append({"component": name, "reason": "component_read_unavailable"})
            return None
        return result
    except (sqlite3.Error, OSError, ValueError):
        failures.append({"component": name, "reason": "component_read_unavailable"})
        return None


def _identity(path):
    st = path.stat()
    return (st.st_dev, st.st_ino)


def _sample(con, name):
    data_version = con.execute("PRAGMA data_version").fetchone()[0]
    schema_version = con.execute("PRAGMA schema_version").fetchone()[0]
    revision = None
    if name == "world-model.sqlite3":
        row = con.execute("SELECT revision FROM world_snapshot_revision WHERE singleton=1").fetchone()
        revision = row[0] if row else None
    return {"data_version": data_version, "schema_version": schema_version,
            "native_revision": revision}


def capture(root, reader, *, executive=False):
    root = Path(root)
    names = CORE + (EXECUTIVE if executive else ())
    rows, monitors = [], {}
    with ExitStack() as stack:
        for name in names:
            row = {"store": name, "before": None, "after": None, "status": "unavailable"}
            rows.append(row)
            try:
                owner = "server_integrated" if name in CORE else "server_attention_integrated"
                path = owned_path(root, owner, name)
                identity = _identity(path)
                con = stack.enter_context(closing(sqlite3.connect(
                    path.as_uri()+"?mode=ro", uri=True, timeout=.25)))
                row["before"] = _sample(con, name)
                monitors[name] = (path, identity, con)
            except (OSError, sqlite3.Error, OwnershipError):
                continue
        failures = []
        token = _BLOCKED.set(_BLOCKED.get() | (set(names) - monitors.keys()))
        try:
            result = partial_read("composite", reader, failures)
        finally:
            _BLOCKED.reset(token)
        if result is None:
            result = {"ok": False, "summary": {}, "error": "composite_read_unavailable"}
        failures.extend(result.pop("_snapshot_read_failures", []))
        for row in rows:
            name = row["store"]
            if name not in monitors:
                continue
            path, identity, con = monitors[name]
            try:
                row["after"] = _sample(con, name)
                if _identity(path) != identity:
                    row["status"] = "store_replaced"
                elif row["before"] != row["after"]:
                    row["status"] = "change_observed"
                else:
                    row["status"] = "no_change_observed"
            except (OSError, sqlite3.Error):
                row["status"] = "unavailable"
    partial = bool(failures) or any(r["status"]=="unavailable" for r in rows)
    changed = any(r["status"] in {"change_observed","store_replaced"} for r in rows)
    result["snapshot_consistency"] = {
        "schema": SCHEMA, "capture_id": str(uuid.uuid4()), "stores": rows,
        "component_failures": failures, "partial": partial,
        "change_observed": changed,
        "status": "partial" if partial else "changed_during_read" if changed else "no_change_observed",
        "cross_store_atomic": False, "global_revision_verified": False,
        "version_scope": "same_connection_observation_window",
        "reconciliation_required": partial or changed,
        "automatic_retry_performed": False, "grants_authority": False,
    }
    return result
