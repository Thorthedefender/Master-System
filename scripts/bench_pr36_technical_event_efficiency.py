"""Synthetic event efficiency comparison; never opens native or production state.

Default workload: 134668 distinct technical operations, each presented with a
duplicate occurrence, unchanged state, retry and health receipt. Baseline is
an intentionally naive synthetic append-only journal, NOT a native MSC baseline.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch
from services.storage.msc_sqlite import durable_connect
from services.fabric import msc_technical_event_journal as ev

FIXTURE="technical-event-efficiency-v1"
DEFAULT_SIZE=134668


def run(size=DEFAULT_SIZE):
    if type(size) is not int or not 1<=size<=1000000:
        raise ValueError("size must be 1..1000000")
    token="synthetic-event-benchmark-"+"x"*32
    grant={"project":"fixture","principal":"owner","token_sha256":hashlib.sha256(token.encode()).hexdigest(),
        "actions":["append","consume","view"],"streams":[{"stream":"bench","origin":"orchestration","permission_ref":"fixture"}],
        "consumers":[{"consumer":"worker","streams":["bench"]}]}
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"MSC_TECHNICAL_EVENT_GRANTS":json.dumps([grant])}):
        class Store:
            def connect(self):
                return durable_connect(Path(tmp)/"guarded.sqlite3")
        store=Store()
        with store.connect() as c:
            ev.install(c)
        scope=ev.authorize("Bearer "+token,"fixture")
        baseline=sqlite3.connect(Path(tmp)/"baseline.sqlite3")
        baseline.execute("CREATE TABLE naive_event(id INTEGER PRIMARY KEY,operation INTEGER,kind TEXT)")
        started=time.perf_counter()
        with baseline:
            for i in range(size):
                baseline.executemany("INSERT INTO naive_event(operation,kind) VALUES(?,?)",
                    [(i,k) for k in ("transition","duplicate","noop","retry","health")])
        baseline_seconds=time.perf_counter()-started
        baseline_rows=baseline.execute("SELECT COUNT(*) FROM naive_event").fetchone()[0]
        baseline.close()
        tracemalloc.start()
        started=time.perf_counter()
        for i in range(size):
            state="running" if i%2==0 else "completed"
            base={"stream":"bench","operation_key":f"op-{i}","occurrence_key":f"occ-{i}",
                "expected_version":i,"event_type":"state_transition","state":state,
                "correlation":f"chain-{i}","confirm":True}
            result=ev.append(store,scope,base)
            assert result["version"]==i+1 and result["scheduled"]
            replay=ev.append(store,scope,{**base,"occurrence_key":f"duplicate-{i}"})
            assert replay["event_id"]==result["event_id"]
            noop=ev.append(store,scope,{**base,"operation_key":f"noop-{i}","occurrence_key":f"noop-{i}",
                "expected_version":i+1})
            assert not noop["scheduled"]
            for typ in ("retry","health"):
                ev.append(store,scope,{**base,"operation_key":f"{typ}-{i}","occurrence_key":f"{typ}-{i}",
                    "expected_version":i+1,"event_type":typ,"state":None})
            if (i+1)%100==0 or i==size-1:
                batch=ev.consume_batch(store,scope,{"consumer":"worker","streams":["bench"],"limit":100,"confirm":True})
                assert all(not x.get("state") for x in batch["items"])
        elapsed=time.perf_counter()-started
        _,peak=tracemalloc.get_traced_memory()
        tracemalloc.stop()
        started=time.perf_counter()
        counts=ev.census(store,scope)
        census_seconds=time.perf_counter()-started
        assert counts["logical_events"]==size
        assert counts["physical_occurrence_receipts"]==baseline_rows==size*5
        assert not ev.pending(store,scope,"worker","bench")["items"]
        return {"fixture":FIXTURE,"synthetic":True,"logical_operations":size,"baseline_naive_rows":baseline_rows,
            "guarded_logical_events":counts["logical_events"],"guarded_occurrence_receipts":counts["physical_occurrence_receipts"],
            "scheduled_event_reduction":1-counts["logical_events"]/baseline_rows,
            "baseline_seconds":baseline_seconds,"guarded_seconds":elapsed,"guarded_operations_per_second":size/elapsed,
            "guarded_peak_python_bytes":peak,"census_seconds":census_seconds,"native_baseline_measured":False,
            "physical_storage_reduction_measured":False,"overnight_soak_completed":False}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size",type=int,default=DEFAULT_SIZE)
    print(json.dumps(run(p.parse_args().size),indent=2,sort_keys=True))
