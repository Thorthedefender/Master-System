"""PR37-113: impact-sensitive independent evidence gate; preference is not evidence."""
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_reasoning_uncertainty import initial_support

SCHEMA="MSC-EVIDENCE-SUFFICIENCY-1.0"
SOURCE_LANES=frozenset({"memory","world_entity","association","world_relation"})
MAX_SOURCE_ROWS=320
POLICY={"declared_read":{"minimum_bound":.35,"minimum_authenticated_sources":1},
        "high_impact":{"minimum_bound":.35,"minimum_authenticated_sources":2},
        "unknown":{"minimum_bound":.35,"minimum_authenticated_sources":2}}


def source_diversity(manifest):
    """Observed provenance is NOT source authentication or independence.

    Same referenced source across retrieval lanes counts once as an observed
    origin. No asserted fact, local record or duplicated memory counts toward
    the authenticated minimum; raw origin identifiers are not returned.
    """
    items=manifest.get("items")
    if type(items) is not list or len(items)>MAX_SOURCE_ROWS:
        raise ValueError("evidence_source_diversity_budget")
    groups={}
    unattributed=0;rows=0;duplicates=0
    for item in items:
        if type(item) is not dict or type(item.get("lane")) is not str:
            raise ValueError("evidence_source_provenance_invalid")
        if item["lane"] not in SOURCE_LANES:
            continue
        rows+=1
        origin=item.get("origin")
        source_ref=item.get("source_reference_sha256")
        if type(origin) is not str or not 1<=len(origin)<=160 or type(source_ref) is not str or len(source_ref)!=64 or any(c not in "0123456789abcdef" for c in source_ref):
            unattributed+=1
            continue
        source_key=digest([origin,source_ref])
        if source_key in groups:
            duplicates+=1
        groups[source_key]=groups.get(source_key,0)+1
    material={"schema":"MSC-EVIDENCE-SOURCE-DIVERSITY-1.0",
        "retained_rows":rows,"distinct_observed_origin_count":len(groups),
        "duplicate_or_correlated_reference_rows":duplicates,
        "unattributed_rows":unattributed,
        "opaque_group_digests":sorted(groups),
        "authenticated_independent_source_count":0,
        "provenance_trusted_as_authentication":False,
        "cross_lanes_independence_verified":False,
        "source_content_truth_verified":False,
        "grants_authority":False}
    return {**material,"diversity_sha256":digest(material)}

def assess(evidence,manifest,graph,seed):
    goal=evidence["normalized_goal"]
    impact=evidence["plan_impact"]
    claims=evidence["claim_verification"]
    steps=impact["steps"]
    if type(steps) is not list or len(steps)>32 or any(type(s) is not dict for s in steps) or impact.get("actual_effect_verified") is not False:
        raise ValueError("evidence_impact_inventory_invalid")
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
    import math
    if type(bound) not in (int,float) or not math.isfinite(bound) or not 0<=bound<=1:
        raise ValueError("evidence_initial_support_invalid")
    # Native retained records are not authenticated independent evidence.
    # Do not accept caller claims of independence or count repetitions.
    diversity=source_diversity(manifest)
    sources=0
    reasons=[]
    if bound<policy["minimum_bound"]:
        reasons.append("planning_support_below_minimum")
    if sources<policy["minimum_authenticated_sources"]:
        reasons.append("independent_authenticated_evidence_missing")
    if diversity["duplicate_or_correlated_reference_rows"]:
        reasons.append("retained_source_provenance_repeated")
    if diversity["unattributed_rows"]:
        reasons.append("retained_source_provenance_unattributed")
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
        "source_diversity":diversity,
        "initial_planning_bound":bound,"independent_authenticated_sources":sources,
        "evidence_reasons":sorted(reasons),"review_hold":bool(reasons),
        "input_sha256":digest({"goal":goal,"impact":impact,"claims":claims,"manifest":manifest,
          "graph":graph,"seed":seed,"constraints":evidence["constraint_verification"],
          "feasibility":evidence["plan_feasibility"]}),
        "preference_score_used":False,"calibration_thresholds_live_validated":False,
        "source_truth_verified":False,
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
