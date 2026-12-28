"""PR37-090: allowlisted evidence rationale, never raw private reasoning."""
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_missing_information import ACTIONS

SCHEMA="MSC-EVIDENCE-RATIONALE-1.0"
LANES=("objective","constraint","observation","memory","world_summary","world_entity","world_relation","association","logic_evaluation")
CHECKS=("constraint_verification","numerical_verification","temporal_verification","step_consistency",
        "counterexample_search","alternative_hypotheses","causal_guard","context_authority_boundary","reasoning_termination","domain_adapter","intent_boundary","multi_goal_context","normalized_goal","goal_decomposition","plan_graph","plan_alternatives")
UUID=re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}")
STAMP=re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)")

def count(value):
    if type(value) is not int or not 0<=value<=1000000:
        raise ValueError("rationale_count_invalid")
    return value

def build(cycle):
    ev=cycle["evidence"]
    manifest=cycle["context_manifest"]
    lanes={lane:0 for lane in LANES}
    for row in manifest["items"]:
        lane=row["lane"]
        if lane in lanes:
            lanes[lane]+=1
    claims=ev["claim_verification"]["claims"]
    linked=sum(x["status"]=="provenance_linked_hypothesis" for x in claims)
    alternatives=ev["alternative_hypotheses"]
    conflicts=count(cycle["contradiction_graph"]["count"])
    groups=alternatives["groups"]
    held=[key for key in CHECKS if ev[key]["review_hold"] is not False]
    info=ev["missing_information"]
    requested={x["category"] for x in info["checklist"]}
    categories=[k for k in ACTIONS if k in requested]
    disposition=ev["abstention"]["disposition"]
    if disposition not in ("abstain","candidate_review_only"):
        raise ValueError("rationale_disposition_invalid")
    if (held or categories or conflicts) and disposition!="abstain":
        raise ValueError("rationale_hold_missing")
    score=cycle["confidence"]
    if type(score) not in (int,float) or not 0<=score<=.35:
        raise ValueError("rationale_score_invalid")
    # No goal, values, free text, source IDs, hashes of private values, rule
    # names, trace, proposal content, candidate plan, or embedded credentials.
    return {"schema":SCHEMA,"disposition":disposition,
        "summary":"Evidence requires review before a conclusion." if disposition=="abstain" else "A candidate is available for human review only.",
        "retained_context_counts":lanes,"reported_observation_count":len(ev["observations"]),
        "runtime_declaration_count":len(ev["declarations"]),"linked_hypothesis_count":linked,
        "unverified_hypothesis_count":len(claims)-linked,"verified_external_fact_count":0,
        "alternatives":{"group_count":len(groups),"competing_value_groups":sum(count(g["distinct_value_count"])>1 for g in groups),
            "retained_count":count(alternatives["retained_count"]),"omitted_count":count(alternatives["omitted_count"]),"winner_selected":False},
        "conflict_count":conflicts,"held_checks":held,"review_categories":categories,
        "planning_score_ceiling":score,"statistical_probability":False,
        "source_references_redacted":True,"private_trace_included":False,"raw_evidence_included":False,
        "external_execution_allowed":False,"final_conclusion_verified":False,"grants_authority":False}

def verify_cycle_rationale(cycle):
    expected=build(cycle)
    if canonical(expected)!=canonical(cycle["evidence"]["evidence_rationale"]):
        raise ValueError("evidence_rationale_stale")
    return expected

def history_preview(cycle,created_at,stages):
    # Rebuild, do not echo arbitrary persisted fields even on tampering.
    try:
        rationale=verify_cycle_rationale(cycle)
    except (ValueError,TypeError,KeyError,AttributeError):
        rationale={"schema":SCHEMA,"status":"unavailable","summary":"Redacted rationale unavailable for this record.",
                   "private_trace_included":False,"raw_evidence_included":False,"grants_authority":False}
    cid=cycle.get("cycle_id") if type(cycle) is dict else None
    safe_stages={}
    for lane in ("core","executive"):
        row=stages.get(lane,{}) if type(stages) is dict else {}
        if type(row) is dict and row.get("stage") in ("context","inference","verification","disposition","failed","invalid_receipts"):
            safe_stages[lane]={"stage":row["stage"],"status":"candidate_complete" if row.get("status")=="candidate_complete" else "incomplete"}
    return {"cycle_id":cid if type(cid) is str and UUID.fullmatch(cid) else None,
            "goal":"Redacted reasoning objective","created_at":created_at if type(created_at) is str and STAMP.fullmatch(created_at) else None,
            "confidence":rationale.get("planning_score_ceiling",0),
            "evidence_rationale":rationale,"cognitive_lifecycle":safe_stages,
            "action":{"status":"candidate_only","requires_human_approval":True,"may_execute":False,"external_execution_performed":False},
            "final_conclusion_verified":False,"trace":[],"raw_history_redacted":True,
            "historical_only":True,"current_evidence_verified":False}
