"""Synthetic learning queue benchmark and bounded routine-stage soak fixture."""
import argparse
import hashlib
import json
import os
import tempfile
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_store import HumanIdentityStore
from services.fabric import msc_technical_learning_review as learn


def run(size=100):
    if type(size) is not int or not 1<=size<=1000:
        raise ValueError("size must be 1..1000")
    token="synthetic-learning-benchmark-"+"x"*32
    entries=[]
    bodies=[]
    for i in range(size):
        key={"source_id":"fixture","source_revision":"v1","occurrence_id":f"obs-{i}"}
        lesson={"subject":f"service-{i}","kind":"service","lesson":"check_dependency","reason":"technical_error"}
        entry={**key,"lesson":lesson,"permission_ref":"fixture","evidence_receipt":f"receipt-{i}",
            "retain_until":"9999-01-01","confidence":.8,"impact":"read_only","automation_allowed":i%2==0}
        entries.append(entry)
        bodies.append({**key,"lesson":lesson,"evidence_receipt":entry["evidence_receipt"],"confirm":True})
    grant={"project":"fixture","principal":"owner","token_sha256":hashlib.sha256(token.encode()).hexdigest(),
        "actions":["submit","view","automation"],"observations":entries}
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"MSC_TECHNICAL_LEARNING_GRANTS":json.dumps([grant])}):
        store=HumanIdentityStore(Path(tmp)/"fixture.sqlite3")
        scope=learn.authorize("Bearer "+token,"fixture")
        for i in range(1,size,2):
            learn.submit(store,scope,bodies[i])
        learn.automation_switch(store,scope,{"enabled":True,"revision":0,"confirm":True})
        started=time.perf_counter()
        for i in range(0,size,learn.MAX_BATCH):
            learn.routine_pass(store,scope,bodies[i:i+learn.MAX_BATCH])
        stage_seconds=time.perf_counter()-started
        tracemalloc.start()
        started=time.perf_counter()
        cursor=""
        ids=set()
        pages=0
        while True:
            page=learn.inventory(store,scope,after=cursor,limit=100)
            pages+=1
            for row in page["items"]:
                assert row["candidate_id"] not in ids
                ids.add(row["candidate_id"])
            cursor=page["next"]
            if cursor is None:
                break
        query_seconds=time.perf_counter()-started
        _,peak=tracemalloc.get_traced_memory()
        tracemalloc.stop()
        assert len(ids)==size
        assert page["accepted_count"]==0
        assert page["active_review_count"]==size
        return {"synthetic":True,"fixture_size":size,"pages":pages,"stage_seconds":stage_seconds,
            "query_seconds":query_seconds,"peak_python_bytes":peak,"active_review":page["active_review_count"],
            "automatic_accepted":0,"protected_observations":size//2,
            "unattended_worker_tested":False,"provisional_page_budget_seconds":5,
            "mean_page_budget_met":query_seconds/pages<=5}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--size",type=int,default=100)
    print(json.dumps(run(p.parse_args().size),indent=2))
