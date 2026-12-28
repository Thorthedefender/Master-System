"""Synthetic blocked-queue benchmark, using the real recovery scanner selector."""
import argparse
import json
import sqlite3
import statistics
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"services"/"ingest"))
from msc_ingest_recovery_control import install,next_recovery_page
from msc_ingest_delivery_recovery import install as install_delivery
from msc_ingest_block_recovery import install_block_receipts


def connect(path):
    c=sqlite3.connect(path)
    c.row_factory=sqlite3.Row
    return c


def benchmark(rows=100000,page_size=20):
    if not 100<=rows<=100000 or not 1<=page_size<=100:
        raise ValueError("invalid synthetic benchmark limits")
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/"synthetic.sqlite3"
        with connect(path) as c:
            c.executescript("""
                CREATE TABLE jobs(id TEXT PRIMARY KEY,status TEXT);
                CREATE TABLE artifacts(id TEXT PRIMARY KEY,job_id TEXT,status TEXT,disposition TEXT);
                CREATE INDEX idx_fixture_artifact_job ON artifacts(job_id,id);
                CREATE TABLE artifact_workflow(artifact_id TEXT PRIMARY KEY,stage TEXT,work_state TEXT);
                CREATE TABLE artifact_decisions(seq INTEGER PRIMARY KEY,artifact_id TEXT,decision_id TEXT);
                CREATE INDEX idx_fixture_decisions ON artifact_decisions(artifact_id,seq DESC);
            """)
            install_block_receipts(c)
            install(c)
            install_delivery(c)
            # Large failing job plus 99 small healthy jobs.
            c.executemany("INSERT INTO jobs VALUES(?,'STAGED')",((f"j{i:03}",) for i in range(100)))
            def job(i):
                return "j000" if i<rows-99 else f"j{i-(rows-99)+1:03}"
            c.executemany("INSERT INTO artifacts VALUES(?,?, 'APPROVED','APPROVED_FOR_DOWNSTREAM_IMPORT')",
                ((f"a{i:06}",job(i)) for i in range(rows)))
            c.executemany("INSERT INTO artifact_workflow VALUES(?,'ready_for_projection','active')",((f"a{i:06}",) for i in range(rows)))
            c.executemany("INSERT INTO artifact_decisions(artifact_id,decision_id) VALUES(?,'decision')",((f"a{i:06}",) for i in range(rows)))
            c.executemany("""INSERT INTO ingest_delivery_operation VALUES(?,?, 'decision','env','payload','destination',?,1,
                '2026-01-01T00:00:00+00:00',NULL,NULL,'connect_refused',NULL)""",
                ((f"a{i:06}",f"a{i:06}","uncertain" if i<rows-99 and i%2 else "retry_wait") for i in range(rows)))
        latencies=[]
        peaks=[]
        seen=set()
        selected=0
        pages=(100+page_size-1)//page_size
        for _ in range(pages):
            # Reopen DB every page to simulate process restart.
            with connect(path) as c:
                tracemalloc.start()
                start=time.perf_counter()
                c.execute("BEGIN IMMEDIATE")
                page=next_recovery_page(c,limit=page_size,as_of="2026-01-02T00:00:00+00:00")
                c.commit()
                latencies.append(round((time.perf_counter()-start)*1000,3))
                peaks.append(tracemalloc.get_traced_memory()[1])
                tracemalloc.stop()
                ids=[item["job_id"] for item in page]
                assert len(ids)<=page_size and len(ids)==len(set(ids))
                assert not seen.intersection(ids)
                seen.update(ids)
                selected+=len(ids)
        assert len(seen)==100
        return {"schema":"MSC-INGEST-RECOVERY-LOAD-1.0","synthetic_operations":rows,
            "jobs":100,"page_size":page_size,"pages":pages,"selected":selected,
            "all_jobs_reached":True,"restart_per_page":True,"median_page_ms":statistics.median(latencies),
            "max_page_ms":max(latencies),"peak_python_bytes":max(peaks),
            "memory_scope":"Python allocations only; excludes SQLite native memory",
            "network_dispatch_performed":False,"live_host_sla_verified":False}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows",type=int,default=100000)
    parser.add_argument("--page-size",type=int,default=20)
    args=parser.parse_args()
    print(json.dumps(benchmark(args.rows,args.page_size),indent=2,sort_keys=True))
