"""Synthetic technical semantic retrieval benchmark, no native or live inputs."""
import argparse
import base64
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_store import HumanIdentityStore
from services.fabric import msc_technical_semantic_memory as sem


def run(size=100):
    if type(size) is not int or not 1<=size<=256:
        raise ValueError("size must be 1..256")
    token="semantic-benchmark-"+"x"*32
    raw=b"\n".join(json.dumps({"subject":f"service-{i}","property":"version","value":"1.0"},
        separators=(",",":")).encode() for i in range(size))
    key={"source_id":"manifest","source_revision":"v1"}
    grant={"project":"fixture","principal":"fixture-owner","token_sha256":hashlib.sha256(token.encode()).hexdigest(),
        "actions":["stage","view","review","index"],"sources":[{**key,"sha256":hashlib.sha256(raw).hexdigest(),
        "source_class":"technical_manifest","format":"jsonl","permission_ref":"fixture","retain_until":"9999-01-01",
        "subjects":[{"id":f"service-{i}","kind":"service"} for i in range(size)]}]}
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"MSC_TECHNICAL_SEMANTIC_GRANTS":json.dumps([grant])}):
        store=HumanIdentityStore(Path(tmp)/"fixture.sqlite3")
        scope=sem.authorize("Bearer "+token,"fixture")
        started=time.perf_counter()
        sem.stage(store,scope,{**key,"content_base64":base64.b64encode(raw).decode(),"confirm":True})
        cursor=""
        while True:
            page=sem.inventory(store,scope,after=cursor,limit=100)
            for row in page["items"]:
                body={**key,"candidate_id":row["candidate_id"],"action":"accept"}
                p=sem.preview(store,scope,body)
                sem.review(store,scope,{**body,"revision":p["revision"],"preview_token":p["preview_token"],"confirm":True})
            cursor=page["next"]
            if cursor is None:
                break
        conversion_seconds=time.perf_counter()-started
        p=sem.index_preview(store,scope)
        sem.index_commit(store,scope,{"preview_token":p["preview_token"],"confirm":True})
        latencies=[]
        correct=0
        for i in range(min(size,30)):
            started=time.perf_counter()
            result=sem.search(store,scope,f"service-{i}","version")
            latencies.append(time.perf_counter()-started)
            correct+=int(len(result["items"])==1 and result["items"][0]["value"]=="1.0"
                and result["items"][0]["provenance"][0]["source_revision"]=="v1")
        miss=sem.search(store,scope,"unknown-service","version")
        assert not miss["items"]
        counts=sem.diagnostics(store,scope)
        assert counts["accepted_unique_records"]==size
        ordered=sorted(latencies)
        return {"synthetic":True,"source_units":size,"query_count":len(latencies),"correct":correct,
            "precision_on_fixture":correct/len(latencies),"conversion_seconds":conversion_seconds,
            "p95_query_seconds":ordered[(95*len(ordered)+99)//100-1],"max_query_seconds":max(latencies),
            "unique_yield":counts["unique_yield"],"external_embedding":False,
            "provisional_query_budget_seconds":1.0,"budget_met":max(latencies)<=1.0}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--size",type=int,default=100)
    print(json.dumps(run(parser.parse_args().size),indent=2))
