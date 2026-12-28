"""PR37-095: rebuild admission independently of the candidate's score."""
import hashlib
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_reasoning_uncertainty import initial_support,propagate
from services.fabric.msc_missing_information import missing_information,information_steps
from services.fabric.msc_abstention import native_disposition
from services.fabric.msc_identity_grounding import split_identity_claims
from services.fabric.msc_relationship_grounding import split_relationship_claims

SCHEMA="MSC-INDEPENDENT-SELF-CHECK-1.0"
HOLDS={
    "counterexample_search":"opposing_evidence_review_required",
    "alternative_hypotheses":"alternative_hypotheses_review_required",
    "causal_guard":"causal_evidence_review_required",
    "step_consistency":"step_dependency_review_required",
    "constraint_verification":"hard_constraint_review_required",
    "numerical_verification":"numerical_review_required",
    "temporal_verification":"temporal_review_required",
    "context_authority_boundary":"context_authority_review_required",
    "reasoning_termination":"reasoning_termination_review_required",
    "domain_adapter":"domain_review_required",
    "intent_boundary":"intent_review_required",
    "multi_goal_context":"multi_goal_review_required",
    "goal_arbitration":"goal_arbitration_review_required",
    "plan_preferences":"plan_preferences_review_required",
    "plan_optimization":"plan_optimization_review_required",
    "plan_risk":"plan_risk_review_required",
    "plan_rollback":"plan_rollback_review_required",
    "decision_scope":"decision_scope_review_required",
    "decision_validity":"decision_validity_review_required",
    "plan_branches":"plan_branches_review_required",
    "parallel_plan":"parallel_plan_review_required",
    "deadline_feasibility":"deadline_feasibility_review_required",
    "planning_horizon":"planning_horizon_review_required",
    "normalized_goal":"goal_normalization_review_required",
    "goal_decomposition":"goal_decomposition_review_required",
    "completion_aggregation":"completion_aggregation_review_required",
    "plan_graph":"plan_graph_review_required",
    "plan_alternatives":"plan_alternatives_review_required",
    "plan_feasibility":"plan_feasibility_review_required",
    "plan_impact":"plan_impact_review_required",
    "plan_timing":"plan_timing_review_required",
    "plan_resources":"plan_resources_review_required",
    "evidence_sufficiency":"evidence_sufficiency_review_required",
}

def digest(v):
    return hashlib.sha256(canonical(v)).hexdigest()

def equal(actual,expected,label):
    if canonical(actual)!=canonical(expected):
        raise ValueError("independent_self_check_"+label)

def assess(cycle):
    ev=cycle["evidence"]
    manifest=cycle["context_manifest"]
    graph=cycle["contradiction_graph"]
    logical=cycle["logic"]
    obs=cycle["observations"]
    cleaned,identity=split_identity_claims(obs)
    _,relationship=split_relationship_claims(cleaned)
    equal(cycle["identity_grounding"],identity,"identity")
    equal(cycle["relationship_grounding"],relationship,"relationship")
    raw_gaps=manifest["gaps"]
    if type(raw_gaps) is not list or any(type(gap) is not str or not gap for gap in raw_gaps):
        raise ValueError("independent_self_check_invalid_gaps")
    gaps=set(raw_gaps)
    for receipt,gap in HOLDS.items():
        flag=ev[receipt]["review_hold"]
        if type(flag) is not bool:
            raise ValueError("independent_self_check_invalid_hold")
        if flag:
            gaps.add(gap)
    claims=ev["claim_verification"]
    information=missing_information(manifest={**manifest,"gaps":sorted(gaps)},observations=obs,
        claim_receipt=claims,identity=identity,relationship=relationship)
    equal(ev["missing_information"],information,"missing_information")
    world_error=cycle["world_context"]["summary"].get("average_prediction_error")
    if world_error is None:
        world_error=0.0
    if type(world_error) not in (int,float) or not 0<=world_error<=1:
        raise ValueError("independent_self_check_invalid_world_error")
    initial=initial_support(cycle["memory_recall"],cycle["associative_reasoning"],world_error)
    claim_gaps=list(manifest["gaps"])
    if information["prerequisites_unresolved"]:
        claim_gaps.append("missing_information_checklist")
    if claims["unsupported_applied_keys"]:
        claim_gaps.append("unsupported_material_derivations")
    uncertainty=propagate(initial,gaps=claim_gaps,conflict_count=graph["count"],
        derivations_held=logical["contradiction_guard"]["all_rule_derivations_held"])
    equal(cycle["uncertainty"],uncertainty,"uncertainty")
    equal(cycle["confidence"],uncertainty["planning_score_ceiling"],"score")
    abstention=native_disposition(information,uncertainty,graph,claims)
    equal(ev["abstention"],abstention,"disposition")
    equal(cycle["action"],{"status":"candidate_only","requires_human_approval":True,"may_execute":False,
        "external_execution_performed":False},"action")
    conditional=information_steps(information)
    if conditional is not None:
        equal(cycle["candidate_plan"],conditional,"conditional_plan")
    elif not abstention["candidate_review_permitted"]:
        equal(cycle["candidate_plan"],["Abstain from a substantive conclusion; review the available evidence and its limitations.",
            "Keep the result conditional and request authorized evidence before reconsidering."],"abstention_plan")
    return {"schema":SCHEMA,"request_sha256":digest({k:cycle[k] for k in ("goal","observations","constraints")}),
        "recomputed_information_sha256":digest(information),"recomputed_uncertainty_sha256":digest(uncertainty),
        "recomputed_disposition_sha256":digest(abstention),"candidate_score_used_as_input":False,
        "review_hold":not abstention["candidate_review_permitted"],"structural_policy_reproduced":True,
        "external_truth_verified":False,"grants_authority":False}

def verify_cycle_self_check(cycle):
    expected=assess(cycle)
    equal(cycle["evidence"]["independent_self_check"],expected,"receipt")
    return expected
