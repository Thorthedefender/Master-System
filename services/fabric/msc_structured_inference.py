"""PR37-080: strict, versioned inference output; no factual or execution promotion."""
import hashlib
import json
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_evidence_envelope import evidence_envelope
from services.fabric.msc_abstention import native_disposition
from services.fabric.msc_missing_information import information_steps

SCHEMA="MSC-STRUCTURED-INFERENCE-1.0"
MAX_BYTES=262144
HEX=re.compile(r"[a-f0-9]{64}")

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def require(condition):
    if not condition:
        raise ValueError("structured_inference_contract_invalid")

def build(cycle):
    ev=cycle["evidence"]
    logical=cycle["logic"]
    obs=cycle["observations"]
    require(type(obs) is dict and type(ev["declarations"]) is list)
    declarations={}
    for row in ev["declarations"]:
        require(type(row) is dict and type(row.get("key")) is str and row["key"] not in declarations and "value" in row)
        declarations[row["key"]]=row["value"]
    expected=evidence_envelope(obs,declarations,logical)
    require(all(k in ev and canonical(ev[k])==canonical(v) for k,v in expected.items()))
    # Raw proposed values remain in the retained envelope; use exact references
    # and value hashes rather than duplicating the full trace a third time.
    raw={}
    for row in logical["trace"]:
        for key,value in row["proposed"].items():
            slot=(row["rule_id"],row["round"],key)
            require(slot not in raw)
            raw[slot]=value
    receipt=ev["claim_verification"]
    require(receipt["logic_sha256"]==digest(logical) and receipt["grants_authority"] is False)
    invalid=set(receipt["unsupported_applied_keys"])|set(ev["step_consistency"]["invalidated_keys"])|set(ev["numerical_verification"]["invalidated_target_keys"])
    hypotheses=[]
    seen=set()
    slots=set()
    for claim in receipt["claims"]:
        require(type(claim) is dict and type(claim.get("claim_id")) is str and HEX.fullmatch(claim["claim_id"]) is not None
                and claim["claim_id"] not in seen and type(claim.get("round")) is int and 1<=claim["round"]<=16
                and type(claim.get("rule_id")) is str and type(claim.get("key")) is str
                and claim.get("status") in ("provenance_linked_hypothesis","unverified_hypothesis")
                and claim.get("externally_verified") is False and type(claim.get("applied_in_raw_logic")) is bool
                and type(claim.get("premise_refs")) is list)
        slot=(claim["rule_id"],claim["round"],claim["key"])
        require(slot in raw and slot not in slots and digest(raw[slot])==claim["value_sha256"])
        seen.add(claim["claim_id"])
        slots.add(slot)
        hypotheses.append({"claim_id":claim["claim_id"],"key":claim["key"],"rule_id":claim["rule_id"],"round":claim["round"],
            "value_sha256":claim["value_sha256"],"premise_refs":claim["premise_refs"],
            "status":"held" if claim["key"] in invalid or claim["status"]!="provenance_linked_hypothesis" else "candidate_hypothesis",
            "externally_verified":False})
    require(slots==set(raw))
    score=cycle["confidence"]
    uncertainty=cycle["uncertainty"]
    require(type(score) in (int,float) and 0<=score<=.35 and score==uncertainty["planning_score_ceiling"]
            and uncertainty["statistical_probability"] is False and uncertainty["grants_authority"] is False)
    info=ev["missing_information"]
    abstention=ev["abstention"]
    require(canonical(abstention)==canonical(native_disposition(info,uncertainty,cycle["contradiction_graph"],receipt)))
    holds=("constraint_verification","numerical_verification","temporal_verification","step_consistency",
           "counterexample_search","alternative_hypotheses","causal_guard","context_authority_boundary","reasoning_termination","domain_adapter","intent_boundary","multi_goal_context","normalized_goal","goal_decomposition","plan_graph","plan_alternatives")
    held=any(ev[k]["review_hold"] is not False for k in holds)
    require(not held or (info["prerequisites_unresolved"] is True and abstention["candidate_review_permitted"] is False))
    action=cycle["action"]
    require(canonical(action)==canonical({"status":"candidate_only","requires_human_approval":True,"may_execute":False,"external_execution_performed":False}))
    plan=cycle["candidate_plan"]
    require(type(plan) is list and 1<=len(plan)<=64 and all(type(x) is str and x.strip() and len(x)<=4000 for x in plan))
    conditional=information_steps(info)
    if conditional is not None:
        require(plan==conditional)
    elif not abstention["candidate_review_permitted"]:
        require(plan==["Abstain from a substantive conclusion; review the available evidence and its limitations.",
                        "Keep the result conditional and request authorized evidence before reconsidering."])
    result={"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"run_id":cycle["runtime_context"]["run_id"],
        "reported_observations":[{"key":k,"value_sha256":digest(v),"source":"evidence.observations","verified":False} for k,v in sorted(obs.items())],
        "runtime_declarations":[{"key":k,"value_sha256":digest(v),"source":"evidence.declarations","externally_verified":False} for k,v in sorted(declarations.items())],
        "hypotheses":hypotheses,"verified_external_facts":[],
        "uncertainty":{"planning_score_ceiling":score,"statistical_probability":False,"status":uncertainty["status"],"reasons":uncertainty["reasons"]},
        "disposition":abstention["disposition"],"review_hold":not abstention["candidate_review_permitted"],
        "next_actions":[{"index":i,"kind":"evidence_review" if not abstention["candidate_review_permitted"] else "candidate_plan_review",
                         "text":step,"execution_allowed":False} for i,step in enumerate(plan)],
        "constraints_sha256":digest(cycle["constraints"]),"evidence_receipt_sha256":digest({k:v for k,v in ev.items() if k!="structured_inference"}),
        "final_conclusion_verified":False,"grants_authority":False}
    return deserialize(canonical(result))

def deserialize(raw):
    require(type(raw) is bytes and len(raw)<=MAX_BYTES)
    def unique(pairs):
        out={}
        for k,v in pairs:
            require(k not in out)
            out[k]=v
        return out
    result=json.loads(raw,object_pairs_hook=unique)
    require(type(result) is dict and result.get("schema")==SCHEMA and canonical(result)==raw
            and result.get("grants_authority") is False and result.get("final_conclusion_verified") is False
            and result.get("verified_external_facts")==[])
    require(set(result)=={"schema","cycle_id","run_id","reported_observations","runtime_declarations","hypotheses",
        "verified_external_facts","uncertainty","disposition","review_hold","next_actions",
        "constraints_sha256","evidence_receipt_sha256","final_conclusion_verified","grants_authority"})
    require(all(type(result[k]) is str and result[k] for k in ("cycle_id","run_id")))
    require(all(type(result[k]) is str and HEX.fullmatch(result[k]) for k in ("constraints_sha256","evidence_receipt_sha256")))
    require(type(result["review_hold"]) is bool and result["disposition"]==("abstain" if result["review_hold"] else "candidate_review_only"))
    for lane,source,flag in (("reported_observations","evidence.observations","verified"),
                             ("runtime_declarations","evidence.declarations","externally_verified")):
        require(type(result[lane]) is list)
        seen=set()
        for item in result[lane]:
            require(type(item) is dict and set(item)=={"key","value_sha256","source",flag}
                    and type(item["key"]) is str and type(item["value_sha256"]) is str and HEX.fullmatch(item["value_sha256"])
                    and item["source"]==source and item[flag] is False)
            require(item["key"] not in seen)
            seen.add(item["key"])
    require(type(result["hypotheses"]) is list)
    seen=set()
    slots=set()
    for item in result["hypotheses"]:
        require(type(item) is dict and set(item)=={"claim_id","key","rule_id","round","value_sha256","premise_refs","status","externally_verified"}
                and all(type(item[k]) is str and HEX.fullmatch(item[k]) for k in ("claim_id","value_sha256"))
                and type(item["key"]) is str and type(item["rule_id"]) is str and type(item["round"]) is int and 1<=item["round"]<=16
                and item["status"] in ("held","candidate_hypothesis") and item["externally_verified"] is False
                and type(item["premise_refs"]) is list)
        slot=(item["rule_id"],item["round"],item["key"])
        require(item["claim_id"] not in seen and slot not in slots)
        seen.add(item["claim_id"])
        slots.add(slot)
        for ref in item["premise_refs"]:
            require(type(ref) is dict and set(ref)=={"lane","reference","value_sha256"}
                    and ref["lane"] in ("reported_observation","runtime_declaration","earlier_hypothesis")
                    and type(ref["reference"]) is str and type(ref["value_sha256"]) is str and HEX.fullmatch(ref["value_sha256"]))
    u=result["uncertainty"]
    require(type(u) is dict and set(u)=={"planning_score_ceiling","statistical_probability","status","reasons"}
            and type(u["planning_score_ceiling"]) in (int,float) and 0<=u["planning_score_ceiling"]<=.35
            and u["statistical_probability"] is False and u["status"] in ("unresolved","insufficient_verified_evidence")
            and (u["status"]!="unresolved" or result["review_hold"] is True)
            and type(u["reasons"]) is list and all(type(x) is str for x in u["reasons"]))
    require(type(result["next_actions"]) is list and 1<=len(result["next_actions"])<=64)
    for i,item in enumerate(result["next_actions"]):
        require(type(item) is dict and set(item)=={"index","kind","text","execution_allowed"}
                and type(item["index"]) is int and item["index"]==i and type(item["text"]) is str and 1<=len(item["text"])<=4000 and bool(item["text"].strip())
                and item["kind"]==("evidence_review" if result["review_hold"] else "candidate_plan_review")
                and item["execution_allowed"] is False)
    return result

def verify_cycle_inference(cycle):
    expected=build(cycle)
    if canonical(expected)!=canonical(cycle["evidence"]["structured_inference"]):
        raise ValueError("structured_inference_receipt_stale")
    return expected
