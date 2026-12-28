"""Synthetic 100k-row review inventory load harness. Never opens live ingest data."""
import argparse
import json
import sqlite3
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

if __package__ in (None,""):
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from services.ingest.msc_ingest_review_control import queue_page,install_review_controls


def benchmark(rows=100000, repetitions=5):
    if not 1<=rows<=100000 or not 1<=repetitions<=20:
        raise ValueError("synthetic fixture limits exceeded")
    with sqlite3.connect(":memory:") as c:
        c.row_factory=sqlite3.Row
        c.executescript("""
            CREATE TABLE artifacts(id TEXT PRIMARY KEY,job_id TEXT,status TEXT,disposition TEXT,
                created_at TEXT,domain TEXT,relative_path TEXT,reason TEXT,metadata_json TEXT);
            CREATE TABLE artifact_decisions(seq INTEGER PRIMARY KEY,artifact_id TEXT,action TEXT);
            CREATE INDEX idx_fixture_decisions ON artifact_decisions(artifact_id,seq DESC);
            CREATE TABLE artifact_people(artifact_id TEXT);
            CREATE INDEX idx_fixture_people ON artifact_people(artifact_id);
            CREATE TABLE artifact_people_revisions(seq INTEGER PRIMARY KEY,artifact_id TEXT);
            CREATE TABLE artifact_workflow(artifact_id TEXT PRIMARY KEY,stage TEXT,work_state TEXT);
        """)
        install_review_controls(c)
        c.executemany("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?,?)",
            ((f"fixture{i:06d}","fixture","STAGED","QUARANTINE" if i%5==0 else "REVIEW_REQUIRED",
              "2026-01-01T00:00:00+00:00","archive",f"fixture{i:06d}.txt",
              "manifest requested review","{}") for i in range(rows)))
        c.commit()
        results=[]
        for label,filters in (("oldest",{}),("filtered",{"status":"REVIEW_REQUIRED","reason":"explicit_review_request"}),("priority",{"sort":"priority"})):
            timings=[]
            peaks=[]
            response_bytes=0
            for _ in range(repetitions):
                tracemalloc.start()
                start=time.perf_counter()
                page=queue_page(c,"fixture",limit=100,filters=filters,detail=True)
                timings.append(round((time.perf_counter()-start)*1000,3))
                peaks.append(tracemalloc.get_traced_memory()[1])
                tracemalloc.stop()
                response_bytes=max(response_bytes,len(json.dumps(page).encode()))
                expected=rows-(rows+4)//5 if label=="filtered" else rows
                if page["matched_total"]!=expected or len(page["items"])!=min(expected,100):
                    raise AssertionError("inventory counts mismatch")
            results.append({"scenario":label,"latency_ms_median":statistics.median(timings),
                "latency_ms_max":max(timings),"python_peak_bytes_max":max(peaks),
                "response_bytes_max":response_bytes,"page_limit":100})
        return {"schema":"MSC-INGEST-REVIEW-LOAD-1.0","synthetic_rows":rows,"repetitions":repetitions,
                "scenarios":results,"memory_scope":"Python tracemalloc only; SQLite native allocations excluded",
                "live_host_sla_verified":False}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows",type=int,default=100000)
    parser.add_argument("--repetitions",type=int,default=5)
    args=parser.parse_args()
    print(json.dumps(benchmark(args.rows,args.repetitions),indent=2,sort_keys=True))
