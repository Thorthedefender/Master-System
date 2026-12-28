"""PR37-069: immutable per-run assumption revisions and dependency invalidation."""
import hashlib
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-ASSUMPTION-LEDGER-1.0"
MAX_BYTES=262144

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def build_ledger(*,run_id,goal,constraints,observations,runtime_facts,claim_receipt):
    assumptions={}
    for lane,items in (("reported_observation",observations),("runtime_declaration",runtime_facts),
                       ("constraint",{str(i):v for i,v in enumerate(constraints)}),("objective",{"goal":goal})):
        for key,value in items.items():
            aid=digest([lane,key])
            assumptions[aid]={"lane":lane,"reference":key,"revision":digest(value),
                              "unknown":value is None,"externally_verified":False}
    dependencies={}
    claims={}
    for claim in claim_receipt["claims"]:
        cid=claim["claim_id"]
        direct=set()
        unresolved=False
        for ref in claim["premise_refs"]:
            lane,key=ref["lane"],ref["reference"]
            if lane=="earlier_hypothesis":
                parent=dependencies.get(key)
                if parent is None or parent["unresolved"] or parent["value_sha256"]!=ref["value_sha256"]:
                    unresolved=True
                if parent is not None:
                    direct.update(parent["assumption_ids"])
            else:
                aid=digest([lane,key])
                item=assumptions.get(aid)
                if item is None or item["unknown"] or item["revision"]!=ref["value_sha256"]:
                    unresolved=True
                else:
                    direct.add(aid)
        # Stable logical address, separate from run-specific claim ID.
        slot=digest([claim["rule_id"],claim["round"],claim["key"]])
        if slot in claims or cid in dependencies:
            raise ValueError("duplicate_assumption_dependency")
        unresolved=unresolved or claim["status"]!="provenance_linked_hypothesis" or not direct
        entry={"assumption_ids":sorted(direct),"unresolved":unresolved}
        dependencies[cid]={**entry,"value_sha256":claim["value_sha256"]}
        claims[slot]={"claim_id":cid,"value_sha256":claim["value_sha256"],**entry}
    result={"schema":SCHEMA,"run_id":run_id,"assumptions":assumptions,"claims":claims,
            "plan_dependency_ids":sorted(assumptions),"rule_projection_sha256":claim_receipt["logic_sha256"],
            "claim_receipt_sha256":digest(claim_receipt),"historical_snapshot_only":True,
            "grants_authority":False}
    result["revision"]=digest(result)
    if len(canonical(result))>MAX_BYTES:
        raise ValueError("assumption_ledger_budget")
    return result

def validate(ledger):
    if (type(ledger) is not dict or ledger.get("schema")!=SCHEMA
            or ledger.get("grants_authority") is not False
            or ledger.get("historical_snapshot_only") is not True
            or ledger.get("revision")!=digest({k:v for k,v in ledger.items() if k!="revision"})):
        raise ValueError("assumption_ledger_integrity")
    return ledger

def compare_revisions(previous,current):
    """Compare explicitly supplied snapshots; no implicit cross-project lookup."""
    old,new=validate(previous),validate(current)
    before,after=old["assumptions"],new["assumptions"]
    changed={k for k in before.keys()|after.keys() if before.get(k)!=after.get(k)}
    invalidated=[]
    for slot,claim in old["claims"].items():
        replacement=new["claims"].get(slot)
        if (changed.intersection(claim["assumption_ids"]) or replacement is None
                or claim["unresolved"] or replacement["unresolved"]
                or claim["value_sha256"]!=replacement["value_sha256"]
                or claim["assumption_ids"]!=replacement["assumption_ids"]):
            invalidated.append(claim["claim_id"])
    return {"previous_revision":old["revision"],"current_revision":new["revision"],
            "changed_assumption_ids":sorted(changed),"invalidated_claim_ids":sorted(invalidated),
            "prior_plan_reuse_allowed":False,"recompute_required":True,"grants_authority":False}

def verify_cycle_ledger(cycle):
    evidence=cycle["evidence"]
    ledger=validate(evidence["assumption_ledger"])
    declarations=evidence.get("declarations")
    if type(declarations) is not list or any(type(row) is not dict or type(row.get("key")) is not str
                or "value" not in row for row in declarations):
        raise ValueError("assumption_ledger_integrity")
    runtime={x["key"]:x["value"] for x in declarations}
    if len(runtime)!=len(declarations):
        raise ValueError("assumption_ledger_integrity")
    expected=build_ledger(run_id=cycle["runtime_context"]["run_id"],goal=cycle["goal"],
        constraints=cycle["constraints"],observations=cycle["observations"],runtime_facts=runtime,
        claim_receipt=evidence["claim_verification"])
    if ledger!=expected:
        raise ValueError("assumption_ledger_stale")
    return ledger
