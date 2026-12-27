"""Manual bounded synthetic threshold witness for native migration reserve.

Builds private fixture DBs and simulates free-byte observations at threshold.
Never fills a disk, accepts owner paths, activates runtime or authorizes writes.
"""
from __future__ import annotations

from services.system.msc_manual_cli import DiagnosticArgumentParser
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
from time import perf_counter_ns
from types import SimpleNamespace
from unittest.mock import patch

from services.system import msc_migration_disk_admission as disk
from services.system import msc_master_startup_migrations as migration
from services.system.msc_local_evidence_labels import labeled_local_evidence

SCHEMA="MSC-MIGRATION-DISK-THRESHOLD-FIXTURE-1.0"
PAYLOADS=(64*1024,2*1024*1024,5*1024*1024)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _rows(path):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as c:
        rows=c.execute("SELECT id,payload FROM fixture ORDER BY id").fetchall()
        return [(key,len(data),_sha(data)) for key,data in rows]


def measure():
    cases=[]
    with tempfile.TemporaryDirectory(prefix="msc-disk-threshold-") as folder:
        root=Path(folder)
        for index,size in enumerate(PAYLOADS):
            source_dir=root/f"case-{index}"
            target_dir=root/f"candidate-{index}"
            source_dir.mkdir()
            target_dir.mkdir()
            source=source_dir/"master.db"
            target=target_dir/"master.db"
            with closing(sqlite3.connect(source)) as c,c:
                c.execute("CREATE TABLE fixture(id INTEGER PRIMARY KEY,payload BLOB)")
                c.execute("INSERT INTO fixture VALUES(1,?)",(bytes(size),))
            original=source.read_bytes()
            row_projection=_rows(source)
            observed=disk.observe(source)
            required=observed["required_available_bytes"]
            if required is None or observed["status"]!="admitted":
                return {"schema":SCHEMA,**labeled_local_evidence("migration_disk_threshold_fixture"),"status":"held",
                        "reason":"fixture_capacity_observation_unavailable","cases":cases}
            with patch.object(disk.shutil,"disk_usage",return_value=SimpleNamespace(free=required)):
                edge=disk.observe(source)
            with patch.object(disk.shutil,"disk_usage",return_value=SimpleNamespace(free=required-1)):
                start=perf_counter_ns()
                try:
                    migration.apply_startup_migrations(source,(migration.BASE,))
                except migration.MigrationDiskAdmissionError as exc:
                    below=exc.report["reason"]
                else:
                    below="unexpected_admission"
                held_elapsed=perf_counter_ns()-start
            unchanged=source.read_bytes()==original and _rows(source)==row_projection
            # Separate copy with sufficient simulated headroom; actual native
            # migration writes only the disposable target.
            with target.open("xb") as handle:
                handle.write(original)
            actual_target=disk.observe(target)
            if actual_target["status"]!="admitted":
                return {"schema":SCHEMA,**labeled_local_evidence("migration_disk_threshold_fixture"),
                        "status":"held","reason":"actual_fixture_target_capacity_held","cases":cases}
            # A positive synthetic observation may not exceed the actual
            # observed free bytes. Do not weaken a real fixture safety gate.
            synthetic_headroom=min(actual_target["observed_available_bytes"],required+64*1024*1024)
            with patch.object(disk.shutil,"disk_usage",return_value=SimpleNamespace(free=synthetic_headroom)):
                start=perf_counter_ns()
                success=migration.apply_startup_migrations(target,(migration.BASE,))
                admitted_elapsed=perf_counter_ns()-start
            same_rows=_rows(target)==row_projection and source.read_bytes()==original
            cases.append({"fixture_payload_bytes":size,"retained_store_bytes":observed["existing_store_bytes"],
                "threshold_bytes":required,"estimated_pending_write_bytes":edge["estimated_pending_write_bytes"],
                "exact_threshold_admitted":edge["status"]=="admitted","below_threshold_held":below=="disk_reserve_insufficient",
                "original_bytes_and_rows_preserved":unchanged,"separate_candidate_rows_preserved":same_rows,
                "separate_candidate_migrations":success["applied"],"held_elapsed_ns":held_elapsed,
                "candidate_elapsed_ns":admitted_elapsed})
    passed=all(row["exact_threshold_admitted"] and row["below_threshold_held"] and row["original_bytes_and_rows_preserved"]
               and row["separate_candidate_rows_preserved"] and row["separate_candidate_migrations"]==[migration.BASE]
               for row in cases)
    return {"schema":SCHEMA,**labeled_local_evidence("migration_disk_threshold_fixture"),
            "status":"passed" if passed and len(cases)==len(PAYLOADS) else "held","cases":cases,
            "capacity_observations_simulated":True,"physical_disk_filling_performed":False,
            "live_host_verified":False,"owner_write_authorized":False}


def main(argv=None):
    parser=DiagnosticArgumentParser(prog="msc-migration-disk-threshold", description=__doc__)
    parser.parse_args(argv)
    report=measure()
    print(json.dumps(report,sort_keys=True,separators=(",",":")))
    return 0 if report["status"]=="passed" else 2


if __name__=="__main__":
    raise SystemExit(main())
