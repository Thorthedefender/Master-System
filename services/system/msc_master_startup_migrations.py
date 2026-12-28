"""PR37-034: static, versioned, dependency-ordered migrations for master.db.

The schema statements and their durable checkpoints commit together. A crash
between steps leaves completed checkpoints intact; no external effects, data
backfills or cross-database transactions are implied. The existing process lease
remains the startup ownership boundary.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
from types import MappingProxyType

from services.system.msc_master_ownership import owned_path
from services.system.msc_migration_disk_admission import observe as migration_disk_admission

BASE = "master.base.v1"
LIFECYCLE = "master.lifecycle-journal.v1"
PROXY = "master.proxy-active.v1"
INTEGRITY_PROGRESS_INTERVAL = 1000
INTEGRITY_PROGRESS_BUDGET = 10000
CHECKPOINT = """CREATE TABLE IF NOT EXISTS master_startup_migration (
    migration_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL,
    applied_ms INTEGER NOT NULL)"""


class MigrationError(RuntimeError):
    pass


class MigrationDiskAdmissionError(MigrationError):
    """A held local capacity observation; never include actual paths."""
    def __init__(self, report):
        super().__init__(report.get("reason") or "disk_capacity_observation_unavailable")
        self.report=report


@dataclass(frozen=True)
class Migration:
    migration_id: str
    requires: tuple[str, ...]
    statements: tuple[str, ...]

    @property
    def fingerprint(self):
        payload = json.dumps((self.migration_id, self.requires, self.statements),
                             separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


_STEPS = (
    Migration("master.base.v1", (), (
        "CREATE TABLE IF NOT EXISTS decisions(id TEXT PRIMARY KEY, created_at TEXT, action TEXT, target TEXT, note TEXT)",
        "CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY, created_at TEXT, title TEXT, summary TEXT, status TEXT, risk TEXT, target TEXT)",
        "CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY, created_at TEXT, area TEXT, title TEXT, body TEXT)",
        "CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, created_at TEXT, title TEXT, area TEXT, status TEXT, priority TEXT, source TEXT)",
        "CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created_at TEXT, kind TEXT, target TEXT, status TEXT, result TEXT)",
        "CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)",
        "CREATE TABLE IF NOT EXISTS scans(\n        id TEXT PRIMARY KEY, created_at TEXT, root TEXT, file_count INTEGER,\n        dir_count INTEGER, total_bytes INTEGER, manifest_hash TEXT, status TEXT\n    )",
        "CREATE TABLE IF NOT EXISTS project_items(\n        path TEXT PRIMARY KEY, kind TEXT, size INTEGER, mtime REAL, sha256 TEXT,\n        extension TEXT, category TEXT, scanned_at TEXT\n    )",
        "CREATE TABLE IF NOT EXISTS scan_issues(\n        id TEXT PRIMARY KEY, scan_id TEXT, severity TEXT, code TEXT, path TEXT, message TEXT\n    )",
        "CREATE TABLE IF NOT EXISTS health_runs(\n        id TEXT PRIMARY KEY, created_at TEXT, status TEXT, summary TEXT, duration_ms INTEGER\n    )",
        "CREATE TABLE IF NOT EXISTS health_checks(\n        id TEXT PRIMARY KEY, run_id TEXT, created_at TEXT, name TEXT, status TEXT, severity TEXT, target TEXT, message TEXT, evidence TEXT\n    )",
        "CREATE TABLE IF NOT EXISTS issues(\n        id TEXT PRIMARY KEY, created_at TEXT, updated_at TEXT, severity TEXT, status TEXT, source TEXT, code TEXT, title TEXT, target TEXT, message TEXT, evidence TEXT\n    )",
        "CREATE TABLE IF NOT EXISTS capabilities(\n        route TEXT PRIMARY KEY, title TEXT, contract_status TEXT, contract_file TEXT, page_file TEXT,\n        page_role TEXT, implementation_status TEXT, health_status TEXT, classification TEXT, scope TEXT,\n        evidence TEXT, scanned_at TEXT\n    )",
    )),
    Migration("master.lifecycle.v1", ("master.base.v1",), (
        "CREATE TABLE IF NOT EXISTS master_lifecycle (\n                singleton INTEGER PRIMARY KEY CHECK(singleton=1),\n                generation INTEGER NOT NULL, entrypoint TEXT NOT NULL,\n                stage TEXT NOT NULL, recovered_stage TEXT)",
    )),
    Migration("master.lifecycle-journal.v1", ("master.lifecycle.v1",), (
        "CREATE TABLE IF NOT EXISTS master_lifecycle_journal (\n                receipt_id INTEGER PRIMARY KEY AUTOINCREMENT,\n                generation INTEGER NOT NULL, entrypoint TEXT NOT NULL,\n                stage TEXT NOT NULL, reason TEXT NOT NULL,\n                recorded_ms INTEGER NOT NULL, active_requests INTEGER NOT NULL,\n                recovered_stage TEXT,\n                UNIQUE(generation, stage))",
    )),
    Migration("master.proxy-revision.v1", ("master.base.v1",), (
        "CREATE TABLE IF NOT EXISTS master_proxy_config_revision (\n                profile TEXT NOT NULL, revision INTEGER NOT NULL,\n                limits_json TEXT NOT NULL, parent_revision INTEGER,\n                action TEXT NOT NULL, rollback_target INTEGER,\n                PRIMARY KEY(profile,revision))",
    )),
    Migration("master.proxy-active.v1", ("master.proxy-revision.v1",), (
        "CREATE TABLE IF NOT EXISTS master_proxy_config_active (\n                profile TEXT PRIMARY KEY, revision INTEGER NOT NULL,\n                FOREIGN KEY(profile,revision) REFERENCES master_proxy_config_revision(profile,revision))",
    )),
)


def ordered_steps(targets, steps=_STEPS):
    """Deterministic topological plan; reject duplicates, missing edges and cycles."""
    by_id = {step.migration_id: step for step in steps}
    if len(by_id) != len(steps):
        raise MigrationError("duplicate_migration_id")
    result, visiting, visited = [], set(), set()

    def visit(key):
        if key in visited:
            return
        if key in visiting:
            raise MigrationError("migration_dependency_cycle")
        if key not in by_id:
            raise MigrationError("unknown_migration_dependency")
        visiting.add(key)
        for dependency in by_id[key].requires:
            visit(dependency)
        visiting.remove(key)
        visited.add(key)
        result.append(by_id[key])

    # Validate the entire catalog even if only a subset is requested.
    for key in by_id:
        visit(key)
    selected = set()
    def include(key):
        if key not in by_id:
            raise MigrationError("unknown_migration_target")
        if key not in selected:
            selected.add(key)
            for dependency in by_id[key].requires:
                include(dependency)
    for key in targets:
        include(key)
    return tuple(step for step in result if step.migration_id in selected)


_CATALOG = MappingProxyType({step.migration_id: step for step in _STEPS})


def _table_name(statement):
    match = re.match(r"CREATE TABLE IF NOT EXISTS ([a-z_][a-z_0-9]*)\s*\(", statement)
    if match is None:
        raise MigrationError("unsupported_migration_statement")
    return match.group(1)


def _signature(con, table):
    # Table names originate only from static registry DDL.
    columns = tuple((row[1], row[2].upper(), row[5])
                    for row in con.execute(f'PRAGMA table_info("{table}")'))
    unique = set()
    for row in con.execute(f'PRAGMA index_list("{table}")'):
        if row[2] and not row[4]:
            name = row[1].replace('"', '""')
            unique.add(tuple(col[2] for col in con.execute(f'PRAGMA index_info("{name}")')))
    foreign = tuple(sorted(tuple(row[2:]) for row in
                           con.execute(f'PRAGMA foreign_key_list("{table}")')))
    return columns, unique, foreign


def _verify(con, reference, statements):
    for statement in statements:
        table = _table_name(statement)
        obj = con.execute("SELECT type FROM sqlite_master WHERE name=?", (table,)).fetchone()
        if obj is None or obj[0] != "table":
            raise MigrationError("migration_table_missing:" + table)
        actual, expected = _signature(con, table), _signature(reference, table)
        # Retain compatibility with older nullable declarations; do not adopt
        # wrong positional columns, types, primary keys or missing uniqueness/FKs.
        if actual[0] != expected[0] or not expected[1] <= actual[1] or actual[2] != expected[2]:
            raise MigrationError("migration_schema_mismatch:" + table)


def _read_checkpoints(con, reference):
    _verify(con, reference, (CHECKPOINT,))
    checkpoints = con.execute("SELECT migration_id,fingerprint,applied_ms FROM master_startup_migration").fetchall()
    if any(type(key) is not str or type(fingerprint) is not str
           or type(applied_ms) is not int or applied_ms < 0
           for key, fingerprint, applied_ms in checkpoints):
        raise MigrationError("invalid_migration_checkpoint")
    rows = {key: fingerprint for key, fingerprint, _ in checkpoints}
    for key, fingerprint in rows.items():
        step = _CATALOG.get(key)
        if step is None:
            raise MigrationError("unknown_applied_migration")
        if fingerprint != step.fingerprint:
            raise MigrationError("migration_fingerprint_mismatch:" + key)
        if any(dependency not in rows for dependency in step.requires):
            raise MigrationError("migration_checkpoint_dependency_missing:" + key)
        _verify(con, reference, step.statements)
    return rows


def _preflight_existing_schema(con, reference, plan):
    """Check every pre-existing planned object before any checkpoint or DDL.

    The caller holds the existing bootstrap transaction's immediate lock.
    Missing uncheckpointed tables remain planned creations; incompatible
    existing columns, keys, foreign keys or object types are not repaired.
    """
    present = con.execute(
        "SELECT type FROM sqlite_master WHERE name='master_startup_migration'").fetchone()
    applied = _read_checkpoints(con, reference) if present is not None else {}
    for step in plan:
        for statement in step.statements:
            table = _table_name(statement)
            obj = con.execute("SELECT type FROM sqlite_master WHERE name=?", (table,)).fetchone()
            if obj is not None:
                _verify(con, reference, (statement,))
    return applied


def _preflight_integrity(con):
    """Bound full integrity and FK checks before any pending migration write.

    The existing writable handle holds the startup lock; query_only prohibits
    statements that modify it during this preflight. Unlike a separate
    file-mode read-only handle, this connection can check CHECK constraints
    on the reviewed SQLite version. The existing mutation policy is restored
    only after the check, and no failing diagnostic text is emitted.
    """
    prior_query = con.execute("PRAGMA query_only").fetchone()
    prior_trust = con.execute("PRAGMA trusted_schema").fetchone()
    if prior_query != (0,) or prior_trust not in ((0,), (1,)):
        raise MigrationError("integrity_preflight_policy_unavailable")
    remaining = INTEGRITY_PROGRESS_BUDGET

    def progress():
        nonlocal remaining
        remaining -= 1
        return int(remaining <= 0)

    try:
        con.execute("PRAGMA query_only=ON")
        con.execute("PRAGMA trusted_schema=OFF")
        if (con.execute("PRAGMA query_only").fetchone() != (1,) or
                con.execute("PRAGMA trusted_schema").fetchone() != (0,)):
            raise MigrationError("integrity_preflight_policy_unavailable")
        con.set_progress_handler(progress, INTEGRITY_PROGRESS_INTERVAL)
        if con.execute("PRAGMA integrity_check(1)").fetchall() != [("ok",)]:
            raise MigrationError("integrity_preflight_violation")
        if con.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise MigrationError("integrity_preflight_foreign_key_violation")
    except sqlite3.Error:
        raise MigrationError("integrity_preflight_budget_exceeded" if remaining <= 0
                             else "integrity_preflight_unavailable") from None
    finally:
        con.set_progress_handler(None, 0)
        try:
            con.execute("PRAGMA trusted_schema=" + ("ON" if prior_trust == (1,) else "OFF"))
            con.execute("PRAGMA query_only=OFF")
        except sqlite3.Error:
            raise MigrationError("integrity_preflight_policy_unavailable") from None
    if con.execute("PRAGMA query_only").fetchone() != prior_query or con.execute("PRAGMA trusted_schema").fetchone() != prior_trust:
        raise MigrationError("integrity_preflight_policy_unavailable")


def _require_disk_admission(path):
    report=migration_disk_admission(path)
    if report.get("status")!="admitted":
        raise MigrationDiskAdmissionError(report)
    return report


def apply_startup_migrations(path, targets, *, allow_create=False):
    """Apply only registered schema steps to the canonical Master DB.

    This internal bootstrap function is not an HTTP mutation or an approval.
    Existing databases are opened rw; only the base initializer creates a DB.
    """
    path = Path(path)
    targets = tuple(targets)
    if path.name != "master.db" or not targets or (allow_create and targets != (BASE,)):
        raise MigrationError("invalid_migration_store")
    path = owned_path(path.parent, "server", path.name)
    plan = ordered_steps(targets)
    mode = "rwc" if allow_create else "rw"
    applied, existing = [], []
    disk_admission = None
    # A new canonical file must not be created if even the minimum
    # conservative reserve cannot be met.
    if allow_create and not path.exists():
        disk_admission = _require_disk_admission(path)
    with closing(sqlite3.connect(":memory:")) as reference:
        reference.execute(CHECKPOINT)
        for step in ordered_steps(tuple(_CATALOG)):
            for statement in step.statements:
                reference.execute(statement)
        with closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=.5)) as con:
            con.execute("PRAGMA synchronous=FULL")
            with con:
                con.execute("BEGIN IMMEDIATE")
                prior = _preflight_existing_schema(con, reference, plan)
                if any(step.migration_id not in prior for step in plan):
                    disk_admission = _require_disk_admission(path)
                    _preflight_integrity(con)
                observed_data_version = con.execute("PRAGMA data_version").fetchone()
                con.execute(CHECKPOINT)
                _read_checkpoints(con, reference)
            for step in plan:
                with con:
                    con.execute("BEGIN IMMEDIATE")
                    rows = _read_checkpoints(con, reference)
                    if step.migration_id in rows:
                        existing.append(step.migration_id)
                        continue
                    if any(dep not in rows for dep in step.requires):
                        raise MigrationError("migration_dependency_not_applied")
                    # An independent connection can change the database between
                    # per-step commits. Recheck under the new write lock before
                    # proceeding instead of reusing stale integrity evidence.
                    disk_admission = _require_disk_admission(path)
                    current_data_version = con.execute("PRAGMA data_version").fetchone()
                    if current_data_version != observed_data_version:
                        _preflight_integrity(con)
                        observed_data_version = current_data_version
                    for statement in step.statements:
                        con.execute(statement)
                    _verify(con, reference, step.statements)
                    con.execute("INSERT INTO master_startup_migration VALUES(?,?,?)",
                                (step.migration_id, step.fingerprint, time.time_ns() // 1_000_000))
                    # Check the durable receipt and its dependency/schema
                    # invariants while this step is still rollbackable. In
                    # particular, a write-side fixture trigger can otherwise
                    # invalidate the checkpoint before commit.
                    committed_scope = _read_checkpoints(con, reference)
                    if step.migration_id not in committed_scope or not rows.keys() <= committed_scope.keys():
                        raise MigrationError("migration_checkpoint_not_retained")
                    applied.append(step.migration_id)
            # A consistent final observation is separate from the per-step
            # history. Even a no-op reopen must verify every requested target
            # and transitive prerequisite together before returning success.
            with con:
                con.execute("BEGIN")
                verified = _read_checkpoints(con, reference)
                if any(step.migration_id not in verified for step in plan):
                    raise MigrationError("migration_requested_scope_incomplete")
                readiness = {
                    "schema": "MSC-MASTER-MIGRATION-READINESS-1.0",
                    "status": "requested_schema_verified",
                    "requested_targets": list(targets),
                    "verified_migrations": [step.migration_id for step in plan],
                    "covered_store": "master.db",
                    "global_readiness_verified": False,
                    "grants_authority": False,
                }
    return {"schema": "MSC-MASTER-STARTUP-MIGRATION-1.0",
            "applied": applied, "already_applied": existing,
            "covered_store": "master.db", "global_migrations_verified": False,
            "disk_admission": disk_admission,
            "requested_scope_readiness": readiness,
            "grants_authority": False}
