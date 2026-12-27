"""Manual disposable migration interruption/reopen matrix, not runtime restart."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile

from services.system import msc_historical_migration_fixture as historical
from services.system.msc_master_startup_migrations import (
    CHECKPOINT, LIFECYCLE, PROXY, apply_startup_migrations, ordered_steps, _table_name,
)
from services.system.msc_local_evidence_labels import labeled_local_evidence

SCHEMA = "MSC-MIGRATION-RESTART-FIXTURE-1.0"
TARGETS = (LIFECYCLE, PROXY)
# Fixed synthetic interruption at a registered checkpoint insert only.
# Each fixed registry step is exercised separately, never an owner database.
TRIGGER = "fixture_interrupt_checkpoint"


def _schema(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as con:
        return {row[0] for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}


def _case(root, ddl, steps, index):
    case = root / str(index)
    case.mkdir()
    path = case / "master.db"
    historical._seed(path, ddl)
    before, clean = historical._read_original_projection(path)
    before_tables = _schema(path)
    step = steps[index]
    expected_prefix = [s.migration_id for s in steps[:index]]
    expected_suffix = [s.migration_id for s in steps[index:]]
    expected_tables = before_tables | {"master_startup_migration"}
    for completed in steps[:index]:
        expected_tables.update(_table_name(statement) for statement in completed.statements)
    # The fixed migration IDs are values, not SQL input. An ordinary fixture
    # trigger aborts the transaction during checkpoint INSERT, after its DDL.
    with closing(sqlite3.connect(path)) as con, con:
        con.execute(CHECKPOINT)
        literal = step.migration_id.replace("'", "''")
        con.execute(f"CREATE TRIGGER {TRIGGER} BEFORE INSERT ON master_startup_migration "
                    f"WHEN NEW.migration_id='{literal}' BEGIN SELECT RAISE(ABORT,'fixture_interrupt'); END")
    interrupted = False
    try:
        apply_startup_migrations(path, TARGETS)
    except sqlite3.IntegrityError as exc:
        interrupted = str(exc) == "fixture_interrupt"
    prefix, _ = historical._checkpoints(path)
    prefix_exact = sorted(row[0] for row in prefix) == sorted(expected_prefix)
    prefix_fingerprints = {row[0]: row[1] for row in prefix} == {
        s.migration_id: s.fingerprint for s in steps[:index]}
    ddl_rolled_back = _schema(path) == expected_tables
    held_projection, held_integrity = historical._read_original_projection(path)
    if not (interrupted and prefix_exact and prefix_fingerprints and ddl_rolled_back
            and clean and held_integrity and held_projection == before
            and sum(len(v["rows"]) for v in before.values()) == 26):
        return {"step": step.migration_id, "status": "held",
                "reason": "interruption_boundary_not_verified",
                "fixture_interruption_observed": interrupted,
                "prior_checkpoint_prefix_preserved": prefix_exact,
                "interrupted_ddl_rolled_back": ddl_rolled_back}
    with closing(sqlite3.connect(path)) as con, con:
        con.execute(f"DROP TRIGGER {TRIGGER}")
    # Reopen through exactly the same native migration entrypoint.
    resumed = apply_startup_migrations(path, TARGETS)
    final, version = historical._checkpoints(path)
    after, after_integrity = historical._read_original_projection(path)
    repeat = apply_startup_migrations(path, TARGETS)
    repeated, repeated_version = historical._checkpoints(path)
    final_projection, final_integrity = historical._read_original_projection(path)
    retained_prefix = [row for row in final if row[0] in expected_prefix] == prefix
    final_receipts_verified = {row[0]: row[1] for row in final} == {
        s.migration_id: s.fingerprint for s in steps}
    exact = before == held_projection == after == final_projection
    stable = final == repeated and version == repeated_version and not repeat["applied"]
    pass_case = (resumed["applied"] == expected_suffix and resumed["already_applied"] == expected_prefix
                 and retained_prefix and final_receipts_verified and exact and stable
                 and after_integrity and final_integrity)
    return {"step": step.migration_id, "status": "passed" if pass_case else "held",
            "fixture_interruption_observed": interrupted,
            "prior_checkpoint_prefix_preserved": retained_prefix,
            "interrupted_ddl_rolled_back": ddl_rolled_back,
            "after_reopen_applied": resumed["applied"],
            "original_rows_and_ids_preserved": exact,
            "original_projection_sha256": historical._projection_sha(before),
            "reopened_projection_sha256": historical._projection_sha(final_projection),
            "final_receipts_verified": final_receipts_verified,
            "idempotent_reopen": stable, "integrity_verified": after_integrity and final_integrity}


def measure():
    ddl = historical._ddl()
    steps = ordered_steps(TARGETS)
    base = {"schema": SCHEMA, **labeled_local_evidence("migration_restart_fixture"),
            "historical_ddl_sha256": historical.OLD_DDL_SHA256,
            "historical_row_count_per_case": 26,
            "actual_process_death_verified": False, "actual_runtime_restart_verified": False,
            "promotion_supported": False}
    with tempfile.TemporaryDirectory(prefix="msc-migration-restart-") as directory:
        cases = []
        for index in range(len(steps)):
            case = _case(Path(directory), ddl, steps, index)
            cases.append(case)
            if case["status"] != "passed":
                break
    complete = len(cases) == len(steps) and all(case["status"] == "passed" for case in cases)
    return {**base, "status": "passed" if complete else "held",
            "expected_case_count": len(steps), "observed_case_count": len(cases), "cases": cases}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        report = measure()
    except (OSError, ValueError, sqlite3.Error, RuntimeError):
        report = {"schema": SCHEMA, **labeled_local_evidence("migration_restart_fixture"),
                  "status": "held", "reason": "fixture_review_unavailable",
                  "actual_process_death_verified": False, "promotion_supported": False}
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0 if report["status"] == "passed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
