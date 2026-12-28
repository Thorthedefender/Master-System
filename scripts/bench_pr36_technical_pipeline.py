"""Reproducible synthetic capacity/soak harness for the opt-in coordinator.

Runs only in a new temporary database. Does not read native or host data.
The protected fixture remains held; synthetic owner cancellation closes each
cycle so the next distinct manifest can run without clearing review receipts.
"""
import argparse
import base64
import hashlib
import json
import os
import tempfile
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch

from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_identity_enrollment import digest
from services.fabric import msc_technical_run_coordinator as run
from services.fabric import msc_technical_semantic_memory as sem

FIXTURE="pr36-run-capacity-v1"
REVISION="f"*40


def execute(seconds=30,max_cycles=10000):
    if type(seconds) is not int or not 1<=seconds<=43200 or type(max_cycles) is not int or not 1<=max_cycles<=100000:
        raise ValueError("invalid_soak_bounds")
    token="synthetic-run-benchmark-"+"x"*40
    header="Bearer "+token
    project,principal="fixture","fixture-owner"
    base={"project":project,"principal":principal,"token_sha256":hashlib.sha256(token.encode()).hexdigest()}
    cycles=completed=held=0
    durations=[]
    started=time.monotonic()
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"MSC_TECHNICAL_RUN_COMPONENT_REVISION":REVISION}):
        store=HumanIdentityStore(Path(tmp)/"soak.sqlite3")
        tracemalloc.start()
        try:
            while cycles<max_cycles and time.monotonic()-started<seconds:
                phase=time.monotonic()
                items=[]
                for n in range(8):
                    ident=f"fixture-{cycles}-{n}"
                    raw=ident.encode()
                    items.append({"item_id":ident,"source_id":ident,"source_revision":"v1","source_sha256":hashlib.sha256(raw).hexdigest(),
                        "steps":[{"stage":"artifact","input":{"content_base64":base64.b64encode(raw).decode()}}]})
                protected=f"protected-{cycles}"
                raw=b"synthetic protected fixture"
                sha=hashlib.sha256(raw).hexdigest()
                items.append({"item_id":protected,"source_id":protected,"source_revision":"v1","source_sha256":sha,
                    "steps":[{"stage":"semantic","input":{"source_id":protected,"source_revision":"v1",
                        "content_base64":base64.b64encode(raw).decode(),"confirm":True}}]})
                value={"schema":run.SCHEMA,"config":run.CONFIG,"component_revision":REVISION,"cadence_seconds":5,
                    "disk_reserve_bytes":run.MIN_DISK,"memory_reserve_bytes":run.MIN_MEMORY,"accelerator":"cpu","items":items}
                os.environ["MSC_TECHNICAL_RUN_GRANTS"]=json.dumps([{**base,"actions":sorted(run.ACTIONS),
                    "manifest_digests":[digest(value)],"expires_at":"9999-01-01T00:00:00+00:00"}])
                os.environ["MSC_TECHNICAL_SEMANTIC_GRANTS"]=json.dumps([{**base,"actions":["stage","view"],"sources":[{
                    "source_id":protected,"source_revision":"v1","sha256":sha,"source_class":"protected_review",
                    "format":"fact_lines","permission_ref":"fixture","retain_until":"9999-01-01","subjects":[]}]}])
                scope=run.authorize(header,project)
                plan=run.plan(store,scope,{"manifest":value},header)
                if not plan["ready"]:
                    raise RuntimeError("synthetic_resource_or_grant_preflight_failed")
                rid=plan["run_id"]
                run.start(store,scope,{"manifest":value,"preview_token":plan["preview_token"],"confirm":True},header)
                result=run.tick(store,scope,{"manifest":value,"limit":10,"confirm":True},header)
                status=run.inventory(store,scope,rid)
                assert result["processed"]==9 and status["counts"]=={"completed":8,"held":1}
                assert status["integrity_holds"]==0 and not status["all_completed"]
                assert sem.inventory(store,sem.authorize(header,project))["accepted_unique_records"]==0
                assert run.tick(store,scope,{"manifest":value,"limit":10,"confirm":True},header)["processed"]==0
                run.control(store,scope,{"run_id":rid,"action":"cancel","revision":status["revision"],
                    "operation_key":f"cancel-{cycles}","confirm":True})
                completed+=8
                held+=1
                cycles+=1
                if len(durations)<10000:
                    durations.append(time.monotonic()-phase)
                remaining=seconds-(time.monotonic()-started)
                if remaining>0 and cycles<max_cycles:
                    time.sleep(min(5,remaining))
            _,peak=tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        with store.connect() as c:
            observed=c.execute("SELECT COUNT(*) FROM technical_run_step WHERE state='completed'").fetchone()[0]
            protected_count=c.execute("SELECT COUNT(*) FROM technical_run_step WHERE state='held'").fetchone()[0]
            duplicates=c.execute("SELECT COUNT(*) FROM technical_run_step WHERE attempts>1").fetchone()[0]
        assert (observed,protected_count,duplicates)==(completed,held,0)
    elapsed=time.monotonic()-started
    ordered=sorted(durations)
    return {"fixture":FIXTURE,"synthetic":True,"cycles":cycles,"completed_steps":completed,"protected_holds":held,
        "duplicate_attempt_steps":duplicates,"elapsed_seconds":elapsed,"completed_per_second":completed/elapsed,
        "peak_python_bytes":peak,"max_sampled_cycle_seconds":max(ordered) if ordered else None,
        "p95_sampled_cycle_seconds":ordered[(95*len(ordered)+99)//100-1] if ordered else None,
        "twelve_hour_duration_reached":seconds==43200 and elapsed>=43200 and cycles>0,
        "native_effects":0,"host_pilot":False,"automatic_protected_approval":False}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seconds",type=int,default=30)
    p.add_argument("--max-cycles",type=int,default=10000)
    a=p.parse_args()
    print(json.dumps(execute(a.seconds,a.max_cycles),sort_keys=True,indent=2))
