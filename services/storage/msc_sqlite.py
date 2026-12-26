"""Shared durable SQLite policy for MSC-owned persistent stores.

This module centralizes connection durability and non-destructive health checks.
It does not own schemas and never opens another service's database implicitly.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


DURABILITY_SCHEMA = "MSC-SQLITE-DURABILITY-1.0"
DEFAULT_BUSY_TIMEOUT_MS = 30_000


def durable_connect(
    db_path: str | Path,
    *,
    timeout: float = 30.0,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    foreign_keys: bool = True,
) -> sqlite3.Connection:
    """Open a writable MSC SQLite connection with the durable runtime policy."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=float(timeout))
    con.row_factory = sqlite3.Row
    con.execute(f"PRAGMA busy_timeout={max(1, int(busy_timeout_ms))}")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=FULL")
    if foreign_keys:
        con.execute("PRAGMA foreign_keys=ON")
    return con


def sqlite_health(db_path: str | Path) -> dict[str, Any]:
    """Return a read-only integrity/durability report for one SQLite database."""
    path = Path(db_path)
    if not path.is_file():
        return {
            "ok": False,
            "schema": DURABILITY_SCHEMA,
            "path": str(path),
            "exists": False,
            "error": "database_missing",
        }

    try:
        con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10.0)
        con.row_factory = sqlite3.Row
        con.execute(f"PRAGMA busy_timeout={DEFAULT_BUSY_TIMEOUT_MS}")
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        quick = [str(row[0]) for row in con.execute("PRAGMA quick_check").fetchall()]
        # One violating row is sufficient to hold the integrity result. Do not expose raw row IDs.
        fk_ok = con.execute("PRAGMA foreign_key_check").fetchone() is None
        journal_mode = str(con.execute("PRAGMA journal_mode").fetchone()[0]).lower()
        synchronous = int(con.execute("PRAGMA synchronous").fetchone()[0])
        foreign_keys = int(con.execute("PRAGMA foreign_keys").fetchone()[0])
        page_count = int(con.execute("PRAGMA page_count").fetchone()[0])
        freelist_count = int(con.execute("PRAGMA freelist_count").fetchone()[0])
        user_version = int(con.execute("PRAGMA user_version").fetchone()[0])
        application_id = int(con.execute("PRAGMA application_id").fetchone()[0])
        tables = [
            str(row["name"])
            for row in con.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type='table' AND name NOT LIKE 'sqlite_%'
                ORDER BY name
                """
            ).fetchall()
        ]
    except sqlite3.Error as exc:
        return {
            "ok": False,
            "schema": DURABILITY_SCHEMA,
            "path": str(path),
            "exists": True,
            "error": "sqlite_health_failed",
            "detail": str(exc),
        }
    finally:
        try:
            con.close()
        except Exception:
            pass

    quick_ok = quick == ["ok"]
    return {
        "ok": quick_ok and fk_ok,
        "schema": DURABILITY_SCHEMA,
        "path": str(path),
        "exists": True,
        "size_bytes": int(path.stat().st_size),
        "quick_check": quick,
        "foreign_key_check": "ok" if fk_ok else "violation",
        "journal_mode": journal_mode,
        "synchronous": synchronous,
        "foreign_keys": bool(foreign_keys),
        "busy_timeout_ms": DEFAULT_BUSY_TIMEOUT_MS,
        "page_count": page_count,
        "freelist_count": freelist_count,
        "user_version": user_version,
        "application_id": application_id,
        "tables": tables,
        "durability_policy": {
            "expected_journal_mode": "wal",
            "expected_synchronous": 2,
            "expected_foreign_keys": True,
        },
    }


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
            and busy_timeout >= DEFAULT_BUSY_TIMEOUT_MS
        ),
    }
