"""Read-only reconciliation preflight for an explicitly reviewed offline DB copy.

Never reconstruct lease authority from the legacy mutable head. This tool
reports aggregate holds, not deployment approval, identity or execution rights.
"""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time

from services.fabric import msc_autonomy_attempts as attempts
from services.fabric import msc_autonomy_review_leases as leases
from services.fabric import msc_autonomy_tasks as tasks

SCHEMA = "MSC-PR37-LEASE-MIGRATION-PREFLIGHT-1.0"
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
MAX_BYTES = 1024**3
MAX_SECONDS = 30
MAX_RECEIPT = 65536
TASKS = "cognitive_autonomy_tasks"
EVENTS = "cognitive_autonomy_task_events"
HEADS = "cognitive_autonomy_review_leases"
HISTORY = "cognitive_autonomy_review_lease_history"
ATTEMPTS = "cognitive_autonomy_attempts"
ACKS = "cognitive_autonomy_attempt_acks"
CLASSIFICATIONS = "cognitive_autonomy_retry_classifications"
DEBITS = "cognitive_autonomy_retry_debits"
DISPATCH_HOLDS = "cognitive_autonomy_dispatch_holds"
REQUIRED = frozenset({TASKS, EVENTS, HEADS, ATTEMPTS, ACKS, CLASSIFICATIONS, DEBITS, DISPATCH_HOLDS})
LIMITS = {
    TASKS: tasks.MAX_TASKS,
    EVENTS: tasks.MAX_TASKS * tasks.MAX_EVENTS,
    HEADS: tasks.MAX_TASKS,
    HISTORY: tasks.MAX_TASKS * tasks.MAX_EVENTS,
    ATTEMPTS: tasks.MAX_TASKS * attempts.MAX_ATTEMPTS,
    ACKS: tasks.MAX_TASKS * attempts.MAX_ATTEMPTS,
    CLASSIFICATIONS: tasks.MAX_TASKS * attempts.MAX_ATTEMPTS,
    DEBITS: tasks.MAX_TASKS * attempts.MAX_ATTEMPTS,
    DISPATCH_HOLDS: tasks.MAX_TASKS,
}
INVALID_EVIDENCE = (ValueError, PermissionError, TypeError, OverflowError, RecursionError, KeyError)


def _digest(path):
    h = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _sidecars(path):
    return any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal"))


def _report():
    return {
        "schema": SCHEMA,
        "offline_backup_digest_verified": False,
        "sqlite_integrity_verified": False,
        "history_schema_present": False,
        "counts": {},
        "hold_reasons": [],
        "legacy_unbound_task_count": 0,
        "invalid_lease_task_count": 0,
        "invalid_attempt_count": 0,
        "pending_attempt_count": 0,
        "active_reservation_count": 0,
        "reconciliation_clear": False,
        "owner_review_required": True,
        "deployment_permitted": False,
        "repair_performed": False,
        "raw_receipts_included": False,
    }


def _inspect(con, report, deadline):
    holds = set()
    if con.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
        return {"sqlite_integrity_failed"}
    if con.execute("PRAGMA foreign_key_check").fetchone() is not None:
        return {"sqlite_foreign_key_violation"}
    report["sqlite_integrity_verified"] = True
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    report["history_schema_present"] = HISTORY in tables
    if not REQUIRED.issubset(tables):
        return {"review_scope_unavailable"}
    for table, limit in LIMITS.items():
        if table not in tables:
            report["counts"][table] = 0
            continue
        count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        report["counts"][table] = count
        if count > limit:
            holds.add("review_evidence_inventory_limit")
        if con.execute(f"""SELECT 1 FROM {table}
            WHERE typeof(receipt_json)!='text' OR
            length(CAST(receipt_json AS BLOB)) NOT BETWEEN 1 AND ? LIMIT 1""",
            (MAX_RECEIPT,)).fetchone():
            holds.add("review_receipt_size_or_type_invalid")
    if holds:
        return holds

    # Detect rows with no retained parent independently of FK declarations.
    for table in (EVENTS, HEADS, ATTEMPTS, DISPATCH_HOLDS, HISTORY):
        if table in tables and con.execute(f"""SELECT 1 FROM {table} e
            LEFT JOIN {TASKS} t ON e.task_id=t.task_id WHERE t.task_id IS NULL LIMIT 1""").fetchone():
            holds.add("orphan_task_evidence")
    for table in (ACKS, CLASSIFICATIONS, DEBITS):
        if con.execute(f"""SELECT 1 FROM {table} e
            LEFT JOIN {ATTEMPTS} a ON e.attempt_id=a.attempt_id WHERE a.attempt_id IS NULL LIMIT 1""").fetchone():
            holds.add("orphan_attempt_evidence")
    if holds:
        return holds

    for (tid,) in con.execute(f"SELECT task_id FROM {TASKS} ORDER BY task_id"):
        if time.monotonic() > deadline:
            return holds | {"review_evidence_time_limit"}
        try:
            task = tasks.load(con, tid)
            reservations = sum(tasks.verify(raw, "event_sha256")["to_state"] == "RESERVED"
                               for (raw,) in con.execute(f"SELECT receipt_json FROM {EVENTS} WHERE task_id=?", (tid,)))
        except INVALID_EVIDENCE:
            report["invalid_lease_task_count"] += 1
            holds.add("task_lineage_invalid")
            continue
        if task["state"] in ("RESERVED", "RUNNING"):
            report["active_reservation_count"] += 1
            holds.add("active_reservation_requires_review")

        head = con.execute(f"SELECT 1 FROM {HEADS} WHERE task_id=?", (tid,)).fetchone()
        history_count = 0
        if HISTORY in tables:
            history_count = con.execute(f"SELECT COUNT(*) FROM {HISTORY} WHERE task_id=?", (tid,)).fetchone()[0]
        if (not head and reservations) or (head and not history_count):
            report["legacy_unbound_task_count"] += 1
            holds.add("independent_lease_history_missing")
            continue
        if not head and not history_count:
            continue
        try:
            latest = leases.load(con, tid)
            if latest is None or latest["generation"] != reservations:
                raise ValueError("generation_mismatch")
            for generation in range(1, latest["generation"] + 1):
                leases.historical(con, tid, generation)
        except INVALID_EVIDENCE:
            report["invalid_lease_task_count"] += 1
            holds.add("lease_history_binding_invalid")

    # Attempts must bind their historical claim, even if acknowledged.
    for (aid,) in con.execute(f"SELECT attempt_id FROM {ATTEMPTS} ORDER BY attempt_id"):
        if time.monotonic() > deadline:
            return holds | {"review_evidence_time_limit"}
        if HISTORY not in tables:
            report["invalid_attempt_count"] += 1
            holds.add("independent_lease_history_missing")
            continue
        try:
            evidence = attempts.load(con, aid)
            if evidence is None:
                raise ValueError("attempt_missing")
            if evidence["ack"] is None:
                report["pending_attempt_count"] += 1
                holds.add("pending_attempt_requires_review")
        except INVALID_EVIDENCE:
            report["invalid_attempt_count"] += 1
            holds.add("attempt_history_binding_invalid")
    if report["counts"][DISPATCH_HOLDS]:
        holds.add("dispatch_uncertainty_requires_review")
    return holds


def preflight(backup, expected_sha256):
    report = _report()
    if not isinstance(expected_sha256, str) or not SHA256.fullmatch(expected_sha256):
        report["hold_reasons"] = ["expected_digest_invalid"]
        return report
    try:
        requested = Path(backup).absolute()
        if requested.is_symlink() or not requested.is_file():
            raise ValueError("offline_backup_required")
        path = requested.resolve(strict=True)
        if not 0 < path.stat().st_size <= MAX_BYTES:
            report["hold_reasons"] = ["offline_backup_size_limit"]
            return report
        if _sidecars(path):
            report["hold_reasons"] = ["backup_sidecar_present"]
            return report
        if _digest(path) != expected_sha256:
            report["hold_reasons"] = ["backup_digest_mismatch"]
            return report
    except (ValueError, OSError):
        report["hold_reasons"] = ["offline_backup_unavailable"]
        return report

    # Immutable mode avoids journal/SHM creation, but is only valid for an
    # owner-confirmed quiescent standalone copy with sidecars absent.
    deadline = time.monotonic() + MAX_SECONDS
    holds = set()
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True, timeout=1)) as con:
            con.execute("PRAGMA query_only=ON")
            con.execute("PRAGMA trusted_schema=OFF")
            con.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
            con.execute("BEGIN")
            holds = _inspect(con, report, deadline)
    except sqlite3.Error:
        holds.add("review_evidence_time_limit" if time.monotonic() > deadline else "sqlite_inspection_failed")
    try:
        if _sidecars(path) or path.stat().st_size > MAX_BYTES or _digest(path) != expected_sha256:
            holds.add("backup_changed_during_review")
        else:
            report["offline_backup_digest_verified"] = True
    except OSError:
        holds.add("backup_changed_during_review")
    report["hold_reasons"] = sorted(holds)
    report["reconciliation_clear"] = not holds and report["offline_backup_digest_verified"] and report["sqlite_integrity_verified"]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", required=True, help="Owner-reviewed offline standalone SQLite copy")
    parser.add_argument("--expected-sha256", required=True, help="Independently recorded digest of the copy")
    parser.add_argument("--confirm-offline-copy", action="store_true", required=True,
                        help="Confirm this is a quiescent copy, not an active or live database")
    args = parser.parse_args()
    result = preflight(args.backup, args.expected_sha256)
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["reconciliation_clear"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
