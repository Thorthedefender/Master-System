"""Manual historical Master schema rehearsal; disposable data only.

Uses exact pinned PR36 base DDL (no historical server module import), copies
a deterministic populated fixture, applies registered candidate migrations,
closes/reopens both and compares complete original rows/schema. No runtime
startup, supplied file, rollback writes, promotion, or owner/host acceptance.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile

from services.system.msc_master_startup_migrations import BASE, LIFECYCLE, PROXY, apply_startup_migrations
from services.system.msc_master_migration_preflight import review_historical_snapshot
from services.system.msc_local_evidence_labels import labeled_local_evidence
from services.system.msc_fixture_pin_review import verify_pin

SCHEMA = "MSC-HISTORICAL-MIGRATION-FIXTURE-1.0"
OLD_REVISION = "59ccc9bd2dc95b047fd9920a02eaf55dd5d77861"
OLD_SERVER_BLOB = "b0ab3cfe293783d744b3573aa2b85bad5581e3eb"
OLD_DDL_GIT_BLOB = "4cadb7ead83d8239081adf76c87c776fc710ffea"
OLD_DDL_SHA256 = "0f99c9017d6d11384c96efeb1c1db8e5a2f15b9b1518f44c892f44188863435b"
TABLES = ("capabilities", "decisions", "health_checks", "health_runs", "issues", "notes",
          "project_items", "proposals", "runs", "scan_issues", "scans", "settings", "tasks")


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _ddl():
    raw = (Path(__file__).parent / "fixtures" / "msc_pr36_master_schema.sql").read_bytes()
    return verify_pin(raw, sha256=OLD_DDL_SHA256, git_blob=OLD_DDL_GIT_BLOB).decode("utf-8")


def _seed(old, ddl):
    with closing(sqlite3.connect(old)) as con, con:
        con.executescript(ddl)
        for table in TABLES:
            cols = con.execute(f'PRAGMA table_info("{table}")').fetchall()
            for i in range(2):
                # Deterministic synthetic rows for every column in the fixed
                # historical table inventory, including historical primary keys.
                values = [(i+1 if col[2].upper()=="INTEGER" else (i+.25 if col[2].upper()=="REAL"
                           else f"fixture-{table}-{col[1]}-{i}")) for col in cols]
                con.execute(f'INSERT INTO "{table}" VALUES (' + ",".join("?" for _ in cols) + ")",values)


def _read_original_projection(path):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as con:
        con.execute("PRAGMA query_only=ON")
        if con.execute("PRAGMA query_only").fetchone() != (1,):
            raise ValueError("fixture_read_policy_unavailable")
        result = {}
        for table in TABLES:
            schema = con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone()
            cols = con.execute(f'PRAGMA table_info("{table}")').fetchall()
            if schema is None or not cols:
                raise ValueError("fixture_table_missing")
            rows = con.execute(f'SELECT * FROM "{table}" ORDER BY 1').fetchall()
            result[table] = {"schema":schema[0],"columns":cols,"rows":rows}
        integrity=con.execute("PRAGMA integrity_check(1)").fetchone() == ("ok",)
        fk=con.execute("PRAGMA foreign_key_check").fetchone() is None
        return result, integrity and fk


def _projection_sha(value):
    return _sha(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode())


def _checkpoints(path):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as con:
        return con.execute("SELECT migration_id,fingerprint,applied_ms FROM master_startup_migration ORDER BY migration_id").fetchall(),con.execute("PRAGMA schema_version").fetchone()[0]


def measure():
    ddl = _ddl()  # independent byte gate before any fixture is created
    with tempfile.TemporaryDirectory(prefix="msc-historical-schema-") as folder:
        root=Path(folder)
        (root/"old").mkdir()
        (root/"candidate").mkdir()
        old=root/"old"/"master.db"
        candidate=root/"candidate"/"master.db"
        _seed(old,ddl)
        source_bytes=old.read_bytes()
        source_sha=_sha(source_bytes)
        before,old_integrity=_read_original_projection(old)
        preview=review_historical_snapshot(source_bytes,(LIFECYCLE,PROXY))
        if preview["status"]!="inventory_reviewed" or not old_integrity:
            return {"schema":SCHEMA,**labeled_local_evidence("historical_migration_fixture"),"status":"held",
                    "reason":"historical_fixture_preflight_held","host_acceptance_verified":False}
        with candidate.open("xb") as out:
            out.write(source_bytes)
        first=apply_startup_migrations(candidate,(LIFECYCLE,PROXY))
        after,candidate_integrity=_read_original_projection(candidate)
        initial_receipts,initial_schema_version=_checkpoints(candidate)
        second=apply_startup_migrations(candidate,(LIFECYCLE,PROXY))
        reopened,reopened_integrity=_read_original_projection(candidate)
        final_receipts,final_schema_version=_checkpoints(candidate)
        old_reopen,old_reopen_integrity=_read_original_projection(old)
        source_preserved=(old.read_bytes()==source_bytes and old_reopen==before and old_reopen_integrity)
        exact_projection=before==after==reopened
        receipt_stable=initial_receipts==final_receipts and initial_schema_version==final_schema_version
        complete=(len(first["applied"])==5 and len(final_receipts)==5 and not second["applied"]
                  and len(second["already_applied"])==5 and receipt_stable and source_preserved
                  and exact_projection and candidate_integrity and reopened_integrity)
        return {"schema":SCHEMA,**labeled_local_evidence("historical_migration_fixture"),
                "status":"passed" if complete else "held","historical_revision":OLD_REVISION,
                "historical_server_blob":OLD_SERVER_BLOB,"historical_ddl_sha256":OLD_DDL_SHA256,
                "historical_table_count":len(TABLES),"historical_row_count":sum(len(v["rows"]) for v in before.values()),
                "original_projection_sha256":_projection_sha(before),
                "candidate_projection_sha256":_projection_sha(after),
                "reopened_projection_sha256":_projection_sha(reopened),
                "source_sha256":source_sha,"old_source_preserved":source_preserved,
                "exact_original_rows_and_schema_preserved":exact_projection,"candidate_integrity":candidate_integrity,
                "reopened_integrity":reopened_integrity,"applied_migrations":first["applied"],
                "reopen_applied_new_migrations":second["applied"],"checkpoint_and_schema_version_stable":receipt_stable,
                "actual_runtime_restart_performed":False,"rollback_write_verified":False,
                "host_acceptance_verified":False,"promotion_supported":False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        report=measure()
    except (OSError, ValueError, sqlite3.Error, RuntimeError):
        report={"schema":SCHEMA,**labeled_local_evidence("historical_migration_fixture"),
                "status":"held","reason":"historical_fixture_review_unavailable","host_acceptance_verified":False}
    print(json.dumps(report,sort_keys=True,separators=(",",":")))
    return 0 if report["status"]=="passed" else 2


if __name__=="__main__":
    raise SystemExit(main())
