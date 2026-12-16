"""Synthetic technical relational memory benchmark. No live corpus or delivery."""
import argparse
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_technical_relationships import authorize_technical, declare
from services.relational.msc_technical_relational_memory import intake, preview, decide, lookup, reconciliation, notifications


def run(size=100):
    if type(size) is not int or not 1<=size<=999:
        raise ValueError("size must be 1..999")
    token="synthetic-memory-token-"+"x"*32
    project="synthetic-project"
    destination="synthetic-destination"
    keys=[{"source_id":"manifest","occurrence_id":f"link-{i}","source_revision":"v1"} for i in range(size)]
    declarations=[{**k,"predicate":"depends_on","from_id":f"service-{i}","to_id":f"service-{i+1}"}
        for i,k in enumerate(keys)]
    grant={"token_sha256":hashlib.sha256(token.encode()).hexdigest(),"project":project,
        "principal":"synthetic-principal","actions":["declare","memory_intake","memory_review","memory_view","memory_dispatch"],
        "endpoints":[{"endpoint_id":f"service-{i}","kind":"service"} for i in range(size+1)],
        "declarations":[{**d,"permission_ref":"source-fixture"} for d in declarations],
        "memory_grants":[{**k,"destination":destination,"permission_ref":"memory-fixture"} for k in keys]}
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"MSC_TECHNICAL_RELATIONSHIP_GRANTS":json.dumps([grant])}):
        store=HumanIdentityStore(Path(tmp)/"fixture.sqlite3")
        scope=authorize_technical("Bearer "+token,project)
        started=time.perf_counter()
        for d in declarations:
            declare(store,scope,{**d,"confirm":True})
        graph_seconds=time.perf_counter()-started
        started=time.perf_counter()
        for d,k in zip(declarations,keys):
            intake(store,scope,{**d,"destination":destination,"confirm":True})
            body={**k,"destination":destination,"action":"accept"}
            p=preview(store,scope,body)
            decide(store,scope,{**body,"revision":p["revision"],"preview_token":p["preview_token"],
                "operation_key":"synthetic-approval","confirm":True})
        conversion_seconds=time.perf_counter()-started
        started=time.perf_counter()
        cursor=""
        known=None
        seen=set()
        pages=0
        while True:
            page=lookup(store,scope,destination,after=cursor,limit=100,known_at=known)
            known=page["known_at"]
            for row in page["items"]:
                if row["memory_id"] in seen:
                    raise AssertionError("duplicate logical memory")
                seen.add(row["memory_id"])
            pages+=1
            cursor=page["next"]
            if cursor is None:
                break
        lookup_seconds=time.perf_counter()-started
        counts=reconciliation(store,scope,destination)
        queue=notifications(store,scope,destination,limit=100)
        assert len(seen)==size==counts["accepted_eligible_unique_assertions"]
        assert counts["eligible_conversion_rate"]==1
        assert len(queue["items"])==min(size,100)
        return {"synthetic":True,"assertions":size,"unique_memories":len(seen),"pages":pages,
            "eligible_conversion_rate":counts["eligible_conversion_rate"],"graph_seconds":graph_seconds,
            "conversion_seconds":conversion_seconds,"lookup_seconds":lookup_seconds,
            "first_notification_page":len(queue["items"]),"more_notifications":queue["more"],
            "external_delivery_performed":False}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--size",type=int,default=100)
    print(json.dumps(run(parser.parse_args().size),indent=2))
