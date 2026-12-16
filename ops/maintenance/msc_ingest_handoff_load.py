"""Synthetic handoff receipt scan and operation commit latency; no network."""
import argparse
import json
import sqlite3
import statistics
import sys
import tempfile
import time
from pathlib import Path
from datetime import datetime,timezone,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_handoff_contract import install_receipt_evidence,accept_evidence,receipt_scan,RECEIPT_SCHEMA
from msc_ingest_delivery_recovery import install,reserve,begin_send,finish


def benchmark(rows=10000):
    if not 100<=rows<=100000:
        raise ValueError("invalid_fixture_size")
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/"synthetic.sqlite3"
        c=sqlite3.connect(path)
        c.row_factory=sqlite3.Row
        install(c)
        install_receipt_evidence(c)
        c.execute("CREATE TABLE artifacts(id TEXT PRIMARY KEY,job_id TEXT)")
        start=datetime.now(timezone.utc)
        timings=[]
        lags=[]
        for i in range(rows):
            key=f"fixture-{i:08d}"
            now=datetime.now(timezone.utc)
            tick=time.perf_counter()
            with c:
                c.execute("INSERT INTO artifacts VALUES(?,'fixture')",(key,))
                claim=reserve(c,key=key,artifact_id=key,decision_id=key,envelope_hash=key,payload_hash=key,dest="destination",now=now)
                assert begin_send(c,key,claim["token"],now=now)
                accept_evidence(c,key,{"schema":RECEIPT_SCHEMA,"payload_sha256":key,"idempotency_key":key,"receipt_id":key},"verified_https_transport",now.isoformat())
                assert finish(c,key,claim["token"],code="delivered",receipt_id=key,now=now)["state"]=="delivered"
            timings.append((time.perf_counter()-tick)*1000)
            lags.append((now-start).total_seconds()*1000)
        c.close()
        pages=0
        scanned=0
        after=""
        t=time.perf_counter()
        while True:
            with sqlite3.connect(path) as c:
                c.row_factory=sqlite3.Row
                page=receipt_scan(c,after=after,limit=500)
                assert all(x["finding"]=="accepted_receipt_match" for x in page["items"])
                scanned+=len(page["items"])
                pages+=1
                after=page["next_after"]
                if after is None:
                    break
        assert scanned==rows
        timings.sort()
        lags.sort()
        return {"schema":"MSC-INGEST-HANDOFF-LOAD-1.0","synthetic_operations":rows,
            "transaction_p50_ms":statistics.median(timings),"transaction_p95_ms":timings[int(.95*(rows-1))],
            "fixture_queue_lag_p95_ms":lags[int(.95*(rows-1))],"scan_ms":(time.perf_counter()-t)*1000,
            "scan_pages":pages,"all_receipts_matched":True,"network_dispatch_performed":False,
            "host_sla_verified":False}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows",type=int,default=10000)
    print(json.dumps(benchmark(parser.parse_args().rows),indent=2,sort_keys=True))
