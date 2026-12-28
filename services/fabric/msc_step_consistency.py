"""PR37-073: replay structured claim dependencies; fail closed on broken steps."""
import json
from services.fabric.msc_claim_verification import digest
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-STEP-CONSISTENCY-1.0"
MAX_CLAIMS=512
MAX_LINKS=4096

def assess(logical,receipt,ledger):
    if receipt["logic_sha256"]!=digest(logical) or ledger["claim_receipt_sha256"]!=digest(receipt):
        raise ValueError("step_consistency_snapshot_mismatch")
    claims=receipt["claims"]
    if type(claims) is not list or len(claims)>MAX_CLAIMS:
        raise ValueError("step_consistency_budget")
    by_id={}
    for claim in claims:
        cid=claim["claim_id"]
        if cid in by_id:
            raise ValueError("duplicate_step_id")
        by_id[cid]=claim
    declared_assumptions=ledger.get("assumptions")
    if type(declared_assumptions) is not dict or any(type(x) is not dict
            or type(x.get("lane")) is not str or type(x.get("reference")) is not str
            or type(x.get("unknown")) is not bool for x in declared_assumptions.values()):
        raise ValueError("step_consistency_projection_invalid")
    assumptions={(x["lane"],x["reference"]):x for x in declared_assumptions.values()}
    if len(assumptions)!=len(declared_assumptions):
        raise ValueError("step_consistency_projection_invalid")
    raw_steps={}
    for row in logical["trace"]:
        for key,value in row["derived"].items():
            slot=(row["rule_id"],row["round"],key)
            if slot in raw_steps:
                raise ValueError("duplicate_raw_step")
            raw_steps[slot]=(digest(value),row)
    bad=set(receipt["unsupported_applied_keys"])
    invalid={}
    linked={}
    edges=0
    for claim in sorted(claims,key=lambda x:(x["round"],x["claim_id"])):
        cid,key=claim["claim_id"],claim["key"]
        if not claim["applied_in_raw_logic"]:
            continue
        reasons=set()
        step=raw_steps.get((claim["rule_id"],claim["round"],key))
        if claim["status"]!="provenance_linked_hypothesis" or key in bad:
            reasons.add("unsupported_step")
        if step is None or step[0]!=claim["value_sha256"] or key not in logical["facts"] or digest(logical["facts"][key])!=claim["value_sha256"]:
            reasons.add("step_output_mismatch")
        refs=claim["premise_refs"]
        edges+=len(refs)
        if edges>MAX_LINKS:
            raise ValueError("step_dependency_budget")
        parents=[]
        if not refs or (step is not None and len(refs)!=len(step[1]["checks"])):
            reasons.add("incomplete_premise_links")
        for i,ref in enumerate(refs):
            lane,reference=ref["lane"],ref["reference"]
            if lane=="earlier_hypothesis":
                parent=by_id.get(reference)
                if (parent is None or parent["round"]>=claim["round"] or not parent["applied_in_raw_logic"]
                        or parent["value_sha256"]!=ref["value_sha256"]):
                    reasons.add("invalid_parent_step")
                    continue
                parents.append(reference)
                premise_key=parent["key"]
            else:
                a=assumptions.get((lane,reference))
                if a is None or a["unknown"] or a["revision"]!=ref["value_sha256"]:
                    reasons.add("invalid_assumption_revision")
                premise_key=reference
            if step is not None and i<len(step[1]["checks"]):
                check=step[1]["checks"][i]
                if (check["fact"]!=premise_key or check.get("passed") is not True
                        or "actual" not in check or digest(check["actual"])!=ref["value_sha256"]):
                    reasons.add("premise_trace_mismatch")
        linked[cid]=parents
        if reasons:
            invalid[cid]=reasons
            bad.add(key)
    # Every raw applied step must have a corresponding claim, not just a final key.
    declared={(x["rule_id"],x["round"],x["key"]) for x in claims if x["applied_in_raw_logic"]}
    for slot in raw_steps.keys()-declared:
        bad.add(slot[2])
    # Propagate co-derivation and transitive holds until stable. Finite bound:
    # each pass adds a previously unmarked applied claim.
    for _ in range(len(claims)+1):
        changed=False
        for cid,parents in linked.items():
            key=by_id[cid]["key"]
            if cid not in invalid and (key in bad or any(p in invalid or by_id[p]["key"] in bad for p in parents)):
                invalid[cid]={"invalidated_dependency"}
                bad.add(key)
                changed=True
        if not changed:
            break
    return {"schema":SCHEMA,"logic_sha256":digest(logical),"claim_receipt_sha256":digest(receipt),
            "ledger_revision":ledger["revision"],"invalid_steps":[{"claim_id":cid,"reasons":sorted(reasons)} for cid,reasons in sorted(invalid.items())],
            "invalidated_keys":sorted(bad),"dependency_link_count":edges,"review_hold":bool(bad),
            "factual_truth_verified":False,"grants_authority":False}

def verify_cycle_steps(cycle):
    ev=cycle["evidence"]
    expected=assess(cycle["logic"],ev["claim_verification"],ev["assumption_ledger"])
    if expected!=ev["step_consistency"]:
        raise ValueError("step_consistency_stale")
    return expected

def filter_facts(facts,consistency):
    if type(facts) is not dict or type(consistency) is not dict:
        raise ValueError("step_consistency_receipt_invalid")
    keys=consistency.get("invalidated_keys")
    if (consistency.get("schema")!=SCHEMA or consistency.get("factual_truth_verified") is not False
            or consistency.get("grants_authority") is not False
            or type(keys) is not list or len(keys)>MAX_LINKS or any(type(key) is not str for key in keys)
            or len(set(keys))!=len(keys) or consistency.get("review_hold") is not bool(keys)):
        raise ValueError("step_consistency_receipt_invalid")
    return json.loads(canonical({k:v for k,v in facts.items() if k not in keys}))
