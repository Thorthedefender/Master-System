"""PR37-113: impact-sensitive independent evidence gate; preference is not evidence."""
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_reasoning_uncertainty import initial_support

SCHEMA="MSC-EVIDENCE-SUFFICIENCY-1.0"
POLICY={"declared_read":{"minimum_bound":.35,"minimum_authenticated_sources":1},
        "high_impact":{"minimum_bound":.35,"minimum_authenticated_sources":2},
        "unknown":{"minimum_bound":.35,"minimum_authenticated_sources":2}}

def assess(evidence,manifest,graph,seed):
    goal=evidence["normalized_goal"]
    impact=evidence["plan_impact"]
    claims=evidence["claim_verification"]
    steps=impact["steps"]
    effects={s["declared_effect"] for s in steps}
    risks={s["reported_estimate"]["maximum_reported_risk"] for s in steps
           if type(s.get("reported_estimate")) is dict and "maximum_reported_risk" in s["reported_estimate"]}
    if goal["effect"]=="write_requested" or "potential_mutation" in effects or risks & {"high","critical"}:
        tier="high_impact"
    elif goal["effect"]=="read_only" and impact["declared"] and steps and effects=={"declared_read"}:
        tier="declared_read"
    else:
        tier="unknown"
    risk_receipt=evidence.get("plan_risk")
    if risk_receipt is not None and risk_receipt.get("declared"):
        risk_rows=risk_receipt["steps"]
        if any(r["minimum_known_tier"] in ("high","critical") for r in risk_rows):
            tier="high_impact"
        elif any(r["tier"]=="unknown" for r in risk_rows) and tier!="high_impact":
            tier="unknown"
    policy=POLICY[tier]
    bound=seed["initial_planning_score_ceiling"]
    # Native retained records are not authenticated independent evidence.
    # Do not accept caller claims of independence or count repetitions.
    sources=0
    reasons=[]
    if bound<policy["minimum_bound"]:
        reasons.append("planning_support_below_minimum")
    if sources<policy["minimum_authenticated_sources"]:
        reasons.append("independent_authenticated_evidence_missing")
    if manifest["scope_admission_checked"] is not True:
        reasons.append("scope_admission_missing")
    if manifest["gaps"]:
        reasons.append("context_gaps")
    if graph["count"]:
        reasons.append("conflicting_evidence")
    if claims["unsupported_applied_keys"]:
        reasons.append("unsupported_claims")
    if tier=="unknown" or impact["actual_effect_verified"] is not True:
        reasons.append("actual_impact_unverified")
    if evidence["constraint_verification"]["review_hold"] is not False:
        reasons.append("hard_constraints_held")
    if evidence["plan_feasibility"]["review_hold"] is not False:
        reasons.append("plan_feasibility_held")
    receipt={"schema":SCHEMA,"impact_tier":tier,"threshold":dict(policy),
        "initial_planning_bound":bound,"independent_authenticated_sources":sources,
        "evidence_reasons":sorted(reasons),"review_hold":bool(reasons),
        "input_sha256":digest({"goal":goal,"impact":impact,"claims":claims,"manifest":manifest,
          "graph":graph,"seed":seed,"constraints":evidence["constraint_verification"],
          "feasibility":evidence["plan_feasibility"]}),
        "preference_score_used":False,"source_truth_verified":False,
        "execution_allowed":False,"grants_authority":False}
    if risk_receipt is not None:
        receipt["risk_receipt_sha256"]=digest(risk_receipt)
    return {**receipt,"receipt_sha256":digest(receipt)}

def verify_cycle_sufficiency(cycle):
    ev=cycle["evidence"]
    error=max(0.0,min(1.0,float(cycle["world_context"]["summary"].get("average_prediction_error") or 0.0)))
    seed=initial_support(cycle["memory_recall"],cycle["associative_reasoning"],error)
    expected=assess(ev,cycle["context_manifest"],cycle["contradiction_graph"],seed)
    if canonical(expected)!=canonical(ev["evidence_sufficiency"]):
        raise ValueError("evidence_sufficiency_receipt_mismatch")
    if expected["review_hold"] and ev["missing_information"]["prerequisites_unresolved"] is not True:
        raise ValueError("evidence_sufficiency_hold_missing")
    return expected
