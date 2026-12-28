"""Manual private benchmark of native Master migration and local readiness.

Fresh and existing disposable SQLite stores; not a process launch, cold OS
cache measurement, deployed startup, or operational admission.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
from time import perf_counter_ns

from services.system import msc_master_startup_migrations as migrations
from services.system.msc_master_readiness import BootReadiness
from services.system.msc_local_evidence_labels import labeled_local_evidence

SCHEMA = "MSC-STARTUP-TIMING-FIXTURE-1.0"
REPETITIONS = 3


def _checkpoint_projection(path):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as connection:
        rows=connection.execute(
            "SELECT migration_id,fingerprint,applied_ms FROM master_startup_migration ORDER BY migration_id"
        ).fetchall()
        version=connection.execute("PRAGMA schema_version").fetchone()[0]
        integrity=connection.execute("PRAGMA quick_check(1)").fetchone()==("ok",)
    projection=json.dumps([rows,version],sort_keys=True,separators=(",",":")).encode()
    return hashlib.sha256(projection).hexdigest(),len(rows),integrity


def _sample(root, *, fresh):
    path=root/"master.db"
    if path.exists()==fresh:
        raise ValueError("unexpected_fixture_start_state")
    before=perf_counter_ns()
    base=migrations.apply_startup_migrations(path,(migrations.BASE,),allow_create=True)
    remaining=migrations.apply_startup_migrations(path,(migrations.LIFECYCLE,migrations.PROXY))
    after_migration=perf_counter_ns()
    gate=BootReadiness("server",root)
    gate.start()
    end=perf_counter_ns()
    state=gate.snapshot()
    digest,checkpoints,integrity=_checkpoint_projection(path)
    return {
        "mode":"fresh_fixture_store" if fresh else "existing_fixture_store",
        "migration_elapsed_ns":after_migration-before,
        "readiness_elapsed_ns":end-after_migration,
        "total_elapsed_ns":end-before,
        "applied_migrations":base["applied"]+remaining["applied"],
        "readiness_stage":state["stage"],
        "readiness_check_deadline_seconds":state["local_check_deadline_seconds"],
        "checkpoint_count":checkpoints,"checkpoint_projection_sha256":digest,
        "fixture_integrity_observed":integrity,
    }


def measure():
    samples=[]
    result={"schema":SCHEMA,**labeled_local_evidence("startup_timing_fixture"),
            "repetitions":REPETITIONS,"sqlite_version":sqlite3.sqlite_version,
            "host_startup_measured":False,"os_cache_coldness_verified":False,
            "actual_runtime_started":False,"profile":"server_local_fixture",
            "samples":samples}
    try:
        with tempfile.TemporaryDirectory(prefix="msc-startup-timing-") as folder:
            for index in range(REPETITIONS):
                root=Path(folder)/str(index)
                root.mkdir()
                fresh=_sample(root,fresh=True)
                existing=_sample(root,fresh=False)
                stable=(fresh["checkpoint_projection_sha256"]==existing["checkpoint_projection_sha256"])
                valid=(len(fresh["applied_migrations"])==5 and
                       existing["applied_migrations"]==[] and stable and
                       all(s["checkpoint_count"]==5 and s["fixture_integrity_observed"] and
                           s["readiness_stage"]=="ready_local" for s in (fresh,existing)))
                samples.append({"pair":index+1,"fresh":fresh,"existing":existing,
                                "checkpoint_projection_stable":stable})
                if not valid:
                    return {**result,"status":"held","reason":"fixture_startup_postcondition_failed"}
    except (OSError,ValueError,sqlite3.Error,RuntimeError):
        return {**result,"status":"held","reason":"fixture_startup_unavailable"}
    summary={}
    for mode in ("fresh","existing"):
        for metric in ("migration_elapsed_ns","readiness_elapsed_ns","total_elapsed_ns"):
            values=[pair[mode][metric] for pair in samples]
            summary[mode+"_"+metric]={"min":min(values),"max":max(values),"mean":sum(values)//len(values)}
    return {**result,"status":"passed","timing_summary":summary}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    result=measure()
    print(json.dumps(result,sort_keys=True,separators=(",",":")))
    return 0 if result["status"]=="passed" else 2


if __name__=="__main__":
    raise SystemExit(main())
