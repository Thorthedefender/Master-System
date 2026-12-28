"""Bounded synthetic technical graph benchmark; never opens an operator database."""
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_technical_relationships import authorize_technical, declare, graph_page, graph_walk, graph_metrics


def run(size=999):
    if type(size) is not int or not 2 <= size <= 999:
        raise ValueError("size must be 2..999")
    token="synthetic-benchmark-token-"+"x"*32
    project="benchmark-project"
    declarations=[{"source_id":"fixture","occurrence_id":f"edge-{i}","source_revision":"v1",
                   "predicate":"depends_on","from_id":f"service-{i}","to_id":f"service-{i+1}"}
                  for i in range(size)]
    grant={"token_sha256":hashlib.sha256(token.encode()).hexdigest(),"project":project,
           "principal":"benchmark-principal","actions":["declare","view_graph"],
           "endpoints":[{"endpoint_id":f"service-{i}","kind":"service"} for i in range(size+1)],
           "declarations":[{**d,"permission_ref":"fixture-grant"} for d in declarations]}
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"MSC_TECHNICAL_RELATIONSHIP_GRANTS":json.dumps([grant])}):
        store=HumanIdentityStore(Path(tmp)/"synthetic.sqlite3")
        scope=authorize_technical("Bearer "+token,project)
        start=time.perf_counter()
        for d in declarations:
            declare(store,scope,{**d,"confirm":True})
        insert_seconds=time.perf_counter()-start
        seen=set()
        cursor=""
        start=time.perf_counter()
        while True:
            page=graph_page(store,scope,after=cursor,limit=100)
            for item in page["items"]:
                if item["edge_id"] in seen:
                    raise AssertionError("duplicate edge across pages")
                seen.add(item["edge_id"])
            cursor=page["next"]
            if cursor is None:
                break
        page_seconds=time.perf_counter()-start
        start=time.perf_counter()
        walk=graph_walk(store,scope,"service-0",depth=8,limit=200)
        walk_seconds=time.perf_counter()-start
        metrics=graph_metrics(store,scope)
        assert len(seen)==size==metrics["valid_visible_edges"]
        assert len(walk["items"])==min(8,size)
        return {"synthetic":True,"declared_edges":size,"unique_paged_edges":len(seen),
                "walk_edges":len(walk["items"]),"walk_truncated":walk["truncated"],
                "insert_seconds":insert_seconds,"page_seconds":page_seconds,"walk_seconds":walk_seconds}


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--size",type=int,default=999)
    print(json.dumps(run(parser.parse_args().size),indent=2))
