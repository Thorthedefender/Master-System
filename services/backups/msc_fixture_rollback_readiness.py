"""Manual local rollback evidence comparison; fixed disposable fixtures only.

This command does not perform rollback, start a runtime, accept a source or
restore target, or confer authority. Actual rollback-write evidence is absent.
"""
from __future__ import annotations

import argparse
import json
import sqlite3

from services.backups import msc_fixture_restore_drill as restore
from services.system import msc_historical_migration_fixture as migration
from services.system import msc_startup_timing_fixture as startup
from services.system.msc_local_evidence_labels import labeled_local_evidence

SCHEMA = "MSC-FIXTURE-ROLLBACK-READINESS-1.0"


def _matches(report, schema, source):
    if type(report) is not dict or report.get("schema") != schema or report.get("status") != "passed":
        return False
    expected = labeled_local_evidence(source)
    for key, value in expected.items():
        actual = report.get(key)
        if type(actual) is not dict or actual.keys() != value.keys() or any(
                type(actual[k]) is not type(v) or actual[k] != v for k,v in value.items()):
            return False
    return True


def _migration_ok(r):
    keys = ("old_source_preserved", "exact_original_rows_and_schema_preserved", "candidate_integrity",
            "reopened_integrity", "checkpoint_and_schema_version_stable")
    return (_matches(r, migration.SCHEMA, "historical_migration_fixture") and
            all(r.get(key) is True for key in keys) and r.get("historical_revision") == migration.OLD_REVISION and
            r.get("historical_table_count") == 13 and r.get("historical_row_count") == 26 and
            type(r.get("applied_migrations")) is list and len(r["applied_migrations"]) == 5 and
            r.get("reopen_applied_new_migrations") == [] and r.get("actual_runtime_restart_performed") is False and
            r.get("rollback_write_verified") is False and r.get("promotion_supported") is False)


def _startup_ok(r):
    if not (_matches(r,startup.SCHEMA,"startup_timing_fixture") and r.get("actual_runtime_started") is False
            and r.get("host_startup_measured") is False and type(r.get("samples")) is list
            and len(r["samples"]) == startup.REPETITIONS):
        return False
    for pair in r["samples"]:
        if type(pair) is not dict or pair.get("checkpoint_projection_stable") is not True:
            return False
        for key in ("fresh", "existing"):
            row=pair.get(key)
            if (type(row) is not dict or row.get("readiness_stage") != "ready_local" or
                    row.get("fixture_integrity_observed") is not True or row.get("checkpoint_count") != 5):
                return False
    return True


def _restore_ok(r):
    keys=("separate_persistent_fixture_target","source_preserved","row_parity","schema_metadata_parity")
    return (_matches(r,"MSC-FIXTURE-RESTORE-DRILL-1.0","fixture_restore_drill") and
            all(r.get(key) is True for key in keys) and r.get("source_integrity") == "passed" and
            r.get("destination_integrity") == "passed" and r.get("persistent_owner_restore_performed") is False and
            r.get("restore_authorized") is False and r.get("promotion_supported") is False)


def _observe(name, runner, validate):
    try:
        passed = bool(validate(runner()))
        return {"lane":name,"status":"local_fixture_passed" if passed else "held",
                "reason":None if passed else "fixture_result_not_verified"}
    except (OSError,ValueError,sqlite3.Error,RuntimeError,TypeError,KeyError,AttributeError):
        return {"lane":name,"status":"held","reason":"fixture_observation_unavailable"}


def run_review():
    """Run only three fixed disposable fixture witnesses; no live prerequisites inferred."""
    lanes=[_observe("historical_migration",migration.measure,_migration_ok),
           _observe("local_schema_startup",startup.measure,_startup_ok),
           _observe("isolated_restore",restore.run_fixture_drill,_restore_ok),
           {"lane":"rollback_write_compatibility","status":"unverified","reason":"independent_old_runtime_write_witness_required"}]
    local_complete=all(row["status"]=="local_fixture_passed" for row in lanes[:3])
    blockers=[row["lane"] for row in lanes if row["status"]!="local_fixture_passed"]
    blockers += ["actual_runtime_restart","owner_reviewed_host_evidence","separate_owner_acceptance"]
    return {"schema":SCHEMA,"evidence_class":"synthetic_fixture_review","status":"local_review_complete" if local_complete else "local_review_held",
            "lanes":lanes,"remaining_blockers":blockers,"rollback_readiness":"held",
            "actual_runtime_restart_verified":False,"rollback_write_verified":False,
            "actual_host_verified":False,"operation_authorized":False,"promotion_supported":False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    report=run_review()
    print(json.dumps(report,sort_keys=True,separators=(",",":")))
    # A shell consumer must not treat a complete local review as readiness.
    return 2


if __name__=="__main__":
    raise SystemExit(main())
