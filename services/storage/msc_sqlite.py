"""Shared durable SQLite policy for MSC-owned persistent stores.

This module centralizes connection durability and non-destructive health checks.
It does not own schemas and never opens another service's database implicitly.
"""
from __future__ import annotations

import sqlite3
import math
import hashlib
import json
from time import monotonic
from pathlib import Path
from typing import Any
from services.system.msc_local_evidence_labels import labeled_local_evidence


DURABILITY_SCHEMA = "MSC-SQLITE-DURABILITY-1.0"
DEFAULT_BUSY_TIMEOUT_MS = 30_000
MAX_BUSY_TIMEOUT_MS = 30_000
HEALTH_BUSY_TIMEOUT_MS = 500
MAX_REDACTED_TABLE_MARKERS = 100


def _busy_limit(value: int) -> int:
    if type(value) is bool:
        raise ValueError("invalid_sqlite_busy_timeout")
    try:
        return min(MAX_BUSY_TIMEOUT_MS, max(1, int(value)))
    except (ValueError, TypeError, OverflowError):
        raise ValueError("invalid_sqlite_busy_timeout") from None


def _connect_timeout(value: float) -> float:
    if type(value) is bool:
        raise ValueError("invalid_sqlite_connect_timeout")
    try:
        seconds = float(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError("invalid_sqlite_connect_timeout") from None
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("invalid_sqlite_connect_timeout")
    return min(MAX_BUSY_TIMEOUT_MS / 1000, seconds)


def sqlite_contention_code(exc: sqlite3.Error) -> str | None:
    """Use SQLite's typed result code, not error message text."""
    code = getattr(exc, "sqlite_errorcode", None)
    primary = code & 255 if type(code) is int else None
    if primary == sqlite3.SQLITE_BUSY:
        return "sqlite_busy"
    if primary == sqlite3.SQLITE_LOCKED:
        return "sqlite_locked"
    return None



def durable_connect(
    db_path: str | Path,
    *,
    timeout: float = 30.0,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    foreign_keys: bool = True,
) -> sqlite3.Connection:
    """Open a writable MSC SQLite connection with the durable runtime policy."""
    seconds, busy_ms = _connect_timeout(timeout), _busy_limit(busy_timeout_ms)
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=seconds)
    try:
        con.row_factory = sqlite3.Row
        con.execute(f"PRAGMA busy_timeout={busy_ms}")
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=FULL")
        if foreign_keys:
            con.execute("PRAGMA foreign_keys=ON")
        return con
    except BaseException:
        con.close()
        raise


def _redacted_health_report(data: dict[str, Any]) -> dict[str, Any]:
    # This hash applies to only the emitted diagnostic, not source data or
    # raw error messages. It is an evidence identifier, not authentication.
    report = {"schema": DURABILITY_SCHEMA, "path": "<redacted>",
              "diagnostic_redacted": True, **data,
              **labeled_local_evidence("sqlite_health")}
    raw = json.dumps(report, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=True, allow_nan=False).encode("ascii")
    report["diagnostic_sha256"] = hashlib.sha256(raw).hexdigest()
    return report


def sqlite_health(db_path: str | Path, *, busy_timeout_ms: int = HEALTH_BUSY_TIMEOUT_MS) -> dict[str, Any]:
    """Return a read-only integrity/durability report for one SQLite database."""
    busy_ms = _busy_limit(busy_timeout_ms)
    started = monotonic()
    def pressure(state):
        return {"status": state, "wait_budget_ms": busy_ms,
                "wait_budget_scope": "per_sqlite_lock_wait",
                "elapsed_ms": round((monotonic() - started) * 1000, 3),
                "retry_attempts": 0, "write_lock_checked": False}
    path = Path(db_path)
    con = None
    exists = None
    try:
        exists = path.is_file()
        if not exists:
            return _redacted_health_report({
                "ok": False, "exists": False, "error": "database_missing",
                "contention": pressure("unknown"),
            })
        con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=busy_ms / 1000)
        con.row_factory = sqlite3.Row
        con.execute(f"PRAGMA busy_timeout={busy_ms}")
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        quick_ok = [tuple(row) for row in con.execute("PRAGMA quick_check(1)").fetchall()] == [("ok",)]
        # One violating row is sufficient to hold the integrity result. Do not expose raw row IDs.
        fk_ok = con.execute("PRAGMA foreign_key_check").fetchone() is None
        journal_mode = str(con.execute("PRAGMA journal_mode").fetchone()[0]).lower()
        synchronous = int(con.execute("PRAGMA synchronous").fetchone()[0])
        foreign_keys = int(con.execute("PRAGMA foreign_keys").fetchone()[0])
        page_count = int(con.execute("PRAGMA page_count").fetchone()[0])
        freelist_count = int(con.execute("PRAGMA freelist_count").fetchone()[0])
        user_version = int(con.execute("PRAGMA user_version").fetchone()[0])
        application_id = int(con.execute("PRAGMA application_id").fetchone()[0])
        table_count = int(con.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchone()[0])
        size_bytes = int(path.stat().st_size)
    except (sqlite3.Error, OSError, ValueError) as exc:
        contention = sqlite_contention_code(exc) if isinstance(exc, sqlite3.Error) else None
        return _redacted_health_report({
            "ok": False, "exists": exists,
            "error": contention or "sqlite_health_failed",
            "detail": "database contention observed" if contention else "database inspection unavailable",
            "contention": pressure("observed" if contention else "unknown"),
        })
    finally:
        if con is not None:
            con.close()

    return _redacted_health_report({
        "ok": quick_ok and fk_ok,
        "exists": True,
        "size_bytes": size_bytes,
        "quick_check": ["ok"] if quick_ok else ["violation"],
        "foreign_key_check": "ok" if fk_ok else "violation",
        "journal_mode": journal_mode if journal_mode in {"delete", "truncate", "persist", "memory", "wal", "off"} else "unknown",
        "synchronous": synchronous,
        "foreign_keys": bool(foreign_keys),
        "busy_timeout_ms": busy_ms,
        "contention": pressure("none_observed"),
        "page_count": page_count,
        "freelist_count": freelist_count,
        "user_version": user_version,
        "application_id": application_id,
        # Retain the legacy list shape with bounded placeholders. The exact
        # table count is numeric; no identifier or row is returned.
        "tables": ["<redacted>"] * min(table_count, MAX_REDACTED_TABLE_MARKERS),
        "table_count": table_count,
        "table_list_truncated": table_count > MAX_REDACTED_TABLE_MARKERS,
        "durability_policy": {
            "expected_journal_mode": "wal",
            "expected_synchronous": 2,
            "expected_foreign_keys": True,
        },
    })


def verify_connection_policy(con: sqlite3.Connection) -> dict[str, Any]:
    """Inspect the active connection policy without mutating it."""
    journal_mode = str(con.execute("PRAGMA journal_mode").fetchone()[0]).lower()
    synchronous = int(con.execute("PRAGMA synchronous").fetchone()[0])
    foreign_keys = bool(int(con.execute("PRAGMA foreign_keys").fetchone()[0]))
    busy_timeout = int(con.execute("PRAGMA busy_timeout").fetchone()[0])
    return {
        "journal_mode": journal_mode,
        "synchronous": synchronous,
        "foreign_keys": foreign_keys,
        "busy_timeout_ms": busy_timeout,
        "ok": (
            journal_mode == "wal"
            and synchronous == 2
            and foreign_keys
            and DEFAULT_BUSY_TIMEOUT_MS <= busy_timeout <= MAX_BUSY_TIMEOUT_MS
        ),
    }
