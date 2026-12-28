"""PR37-071: compare native alternatives against a common, frozen context.

No generated explanations, probability ranking, or automatic selection.
Multiple rule paths to the same value remain distinguishable.
"""
import hashlib
import json
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-ALTERNATIVE-HYPOTHESES-1.0"
MAX_ALTERNATIVES=256
MAX_BYTES=131072

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def compare(*,manifest,constraints,claims,graph,counterexamples):
    context={"manifest_sha256":digest(manifest),"constraints_sha256":digest(constraints)}
    groups={}
    seen=set()
    omitted=0
    retained=0
    used=0
    def add(address,candidate):
        nonlocal omitted,retained,used
        item={"candidate_id":digest([address,candidate]),**candidate}
        ident=item["candidate_id"]
        if ident in seen:
            return
        seen.add(ident)
        size=len(canonical([address,item]))
        if retained>=MAX_ALTERNATIVES or used+size>MAX_BYTES:
            omitted+=1
            return
        key=canonical(address).decode("ascii")
        groups.setdefault(key,{"address":json.loads(canonical(address)),"alternatives":[]})["alternatives"].append(json.loads(canonical(item)))
        retained+=1
        used+=size
    for claim in claims["claims"]:
        add(["cycle",claim["key"]],{"kind":"rule_hypothesis","origin_ref":claim["claim_id"],
            "rule_id":claim["rule_id"],"value_sha256":claim["value_sha256"],
            "premise_refs":claim["premise_refs"],"status":claim["status"],"externally_verified":False})
    for group in graph["disagreements"]:
        for candidate in group["candidates"]:
            add(group["address"],{"kind":"competing_claim","origin_ref":candidate["claim_id"],
                "value_sha256":digest(candidate["value"]),"status":candidate["status"],"externally_verified":False})
    for row in counterexamples["opposing_rules"]:
        add(["cycle",row["key"]],{"kind":"opposing_rule","origin_ref":row["rule_id"],
            "value_sha256":row["opposing_value_sha256"],"premise_refs":row["premises"],
            "status":row["status"],"externally_verified":False})
    comparisons=[]
    for _,group in sorted(groups.items()):
        candidates=sorted(group["alternatives"],key=lambda x:x["candidate_id"])
        values={x["value_sha256"] for x in candidates}
        comparisons.append({**group,"alternatives":candidates,"distinct_value_count":len(values),
            "status":"competing_values" if len(values)>1 else "multiple_paths" if len(candidates)>1 else "single_retained_candidate",
            "selected_candidate":None})
    source_omitted=counterexamples.get("omitted_opposing_rules")
    complete=(not omitted and type(source_omitted) is int and source_omitted==0
              and counterexamples.get("rule_search_bound") is True
              and type(counterexamples.get("review_hold")) is bool)
    hold=not complete or counterexamples.get("review_hold") is not False or any(g["distinct_value_count"]>1 for g in comparisons)
    result={"schema":SCHEMA,"common_context":context,"groups":comparisons,"retained_count":retained,
            "omitted_count":omitted,"comparison_complete_for_input":complete,
            "review_hold":hold,"constraints_verified":False,"probabilities_assigned":False,
            "external_lookup_dispatched":False,"grants_authority":False}
    if len(canonical(result))>MAX_BYTES*2:
        raise ValueError("alternative_comparison_budget")
    return result

def verify_cycle_alternatives(cycle):
    ev=cycle["evidence"]
    expected=compare(manifest=cycle["context_manifest"],constraints=cycle["constraints"],
        claims=ev["claim_verification"],graph=cycle["contradiction_graph"],counterexamples=ev["counterexample_search"])
    if expected!=ev["alternative_hypotheses"]:
        raise ValueError("alternative_hypotheses_stale")
    return expected
