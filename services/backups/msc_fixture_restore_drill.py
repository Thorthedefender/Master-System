"""Manual synthetic-only persistent SQLite restore rehearsal (PR37-386).

Creates and removes its own isolated fixture directory. Accepts no archive,
database, target path or live host. Never restores an owner's backup.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import tarfile
import tempfile
from time import monotonic_ns

from services.backups.msc_backup_review_cli import (
    _review_archive, _review_sqlite_integrity, _copy_parity, ReviewError,
)
from services.system.msc_local_evidence_labels import labeled_local_evidence


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _fixture_label():
    # The restore drill is explicitly synthetic, not supplied owner data.
    return {"schema":"MSC-FIXTURE-RESTORE-DRILL-1.0","evidence_class":"synthetic_fixture",
            "environment_class":"disposable_local_fixture","workload_revision":1,
            "live_host_verified":False,"persistent_owner_restore_performed":False,
            "promotion_supported":False,"restore_authorized":False,
            **labeled_local_evidence("fixture_restore_drill")}


def _restore_fixture_copy(source_bytes, target):
    """A fresh destination only, under the internally generated fixture root."""
    if target.exists() or target.is_symlink():
        raise ReviewError("fixture_target_exists")
    # File-exclusive creation closes the gap between path existence and open.
    with target.open("xb"):
        pass
    with closing(sqlite3.connect(":memory:")) as source, closing(sqlite3.connect(target)) as dest:
        source.deserialize(source_bytes)
        source.execute("PRAGMA trusted_schema=OFF")
        source.execute("PRAGMA query_only=ON")
        source.backup(dest)
    copied=target.read_bytes()
    exact,cookie_only=_copy_parity(source_bytes,copied)
    return copied,exact,cookie_only


def run_fixture_drill():
    with tempfile.TemporaryDirectory(prefix="msc-restore-fixture-") as folder:
        root=Path(folder)
        original=root/"source.db"
        archive=root/"synthetic.tar.gz"
        target=root/"isolated-destination.db"
        with closing(sqlite3.connect(original)) as con,con:
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("CREATE TABLE parent(id INTEGER PRIMARY KEY, value TEXT)")
            con.execute("CREATE TABLE child(id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES parent(id))")
            con.execute("INSERT INTO parent VALUES(1,'synthetic')")
            con.execute("INSERT INTO child VALUES(1,1)")
        source_bytes=original.read_bytes()
        source_sha=_sha(source_bytes)
        with tarfile.open(archive,"w:gz") as bundle:
            bundle.add(original,arcname="msc/master/master.db")
        archive_bytes=archive.read_bytes()
        archive_sha=_sha(archive_bytes)
        recovery_started_ns=monotonic_ns()
        manifest,stores,required,_,_=_review_archive(archive_bytes,archive_sha,"msc","server")
        manifest_sha=_sha(manifest)
        before=_review_sqlite_integrity(stores,required)
        if before["status"]!="passed" or stores["master_db"]!=source_bytes:
            raise ReviewError("fixture_source_integrity_held")
        copied,exact,cookie_only=_restore_fixture_copy(stores["master_db"],target)
        after=_review_sqlite_integrity({"master_db":copied},required)
        # Reopen both fixed synthetic files independently, read-only.
        # This known fixture compares its complete schema and both tables,
        # not an assertion of general logical parity for arbitrary databases.
        def logical(path):
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as con:
                con.execute("PRAGMA query_only=ON")
                return {
                    "schema":con.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall(),
                    "parent":con.execute("SELECT id,value FROM parent ORDER BY id").fetchall(),
                    "child":con.execute("SELECT id,parent_id FROM child ORDER BY id").fetchall(),
                    "user_version":con.execute("PRAGMA user_version").fetchone()[0],
                    "application_id":con.execute("PRAGMA application_id").fetchone()[0],
                }
        source_logical,destination_logical=logical(original),logical(target)
        row_parity=(source_logical["parent"]==destination_logical["parent"]==[(1,"synthetic")]
                    and source_logical["child"]==destination_logical["child"]==[(1,1)])
        schema_metadata_parity=all(source_logical[k]==destination_logical[k] for k in
                                   ("schema","user_version","application_id"))
        unchanged=(_sha(original.read_bytes())==source_sha and
                   _sha(archive.read_bytes())==archive_sha and _sha(manifest)==manifest_sha)
        passed=bool(after["status"]=="passed" and row_parity and schema_metadata_parity and unchanged)
        # This interval begins at archive review and ends after reopened
        # fixture integrity/parity and source-preservation checks. It excludes
        # fixture preparation and does not represent incident or host downtime.
        recovery_finished_ns=monotonic_ns()
        elapsed=recovery_finished_ns-recovery_started_ns
        # Only compare logical rows from the two fixed fixture tables; equal
        # counts alone cannot establish data preservation.
        source_rows={(table,row[0]):row[1:] for table in ("parent","child")
                     for row in source_logical[table]}
        destination_rows={(table,row[0]):row[1:] for table in ("parent","child")
                          for row in destination_logical[table]}
        measurement={
            "schema":"MSC-FIXTURE-RECOVERY-MEASUREMENT-1.0",
            "status":"measured" if elapsed>=0 else "measurement_held",
            "interval":"archive_review_to_reopened_fixture_verification",
            "elapsed_monotonic_ns":elapsed if elapsed>=0 else None,
            "source_rows":len(source_rows),"destination_rows":len(destination_rows),
            "missing_rows":len(source_rows.keys()-destination_rows.keys()),
            "unexpected_rows":len(destination_rows.keys()-source_rows.keys()),
            "changed_rows":sum(source_rows[key]!=destination_rows[key]
                               for key in source_rows.keys() & destination_rows.keys()),
            "objective_status":"owner_targets_not_reviewed",
            "host_rto_rpo_verified":False,
        }
        return {**_fixture_label(),"status":"passed" if passed else "held",
                "fixture_measurement":measurement,
                "completed_at_utc":datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),
                "separate_persistent_fixture_target":True,"source_preserved":unchanged,
                "exact_copy":exact,"schema_cookie_only_difference":cookie_only,
                "row_parity":row_parity,"schema_metadata_parity":schema_metadata_parity,
                "physical_bytes_required_for_this_synthetic_drill":False,"source_integrity":before["status"],
                "destination_integrity":after["status"],"archive_sha256":archive_sha,
                "manifest_sha256":manifest_sha}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv) # No actual source or target parameters.
    try:
        result=run_fixture_drill()
    except (OSError,sqlite3.Error,ReviewError,AttributeError,ValueError):
        result={**_fixture_label(),"status":"held","reason":"fixture_restore_drill_unavailable"}
    print(json.dumps(result,sort_keys=True,separators=(",",":")))
    return 0 if result["status"]=="passed" else 2


if __name__=="__main__":
    raise SystemExit(main())
