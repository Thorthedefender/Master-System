"""PR37-067: bounded evidence checklist and conditional disposition."""
from types import MappingProxyType

SCHEMA="MSC-MISSING-INFORMATION-1.0"

# Fixed messages only; untrusted observation text cannot become a lookup request.
ACTIONS=MappingProxyType({
    "completion_aggregation":("owner","Obtain independent mandatory child and prerequisite completion evidence; review exceptions without treating them as waivers."),
    "planning_horizon":("owner","Review the retained planning checkpoint, reduce excessive scope or obtain a fresh bounded revision; do not automatically expand the plan."),
    "deadline_feasibility":("owner","Review critical-path duration estimates, missed-deadline risk and actual capacity; do not promise completion from reported estimates."),
    "parallel_plan":("owner","Verify native read/write coverage, resource availability and cross-cycle contention before approving concurrent work."),
    "plan_branches":("owner","Verify conditional predicates and dependency availability; unknown predicates must hold both branches."),
    "decision_validity":("owner","Review expired proposal timing and obtain a new candidate with current native evidence; do not extend an old revision."),
    "decision_scope":("owner","Review exact bounded target identities and verify native affected records and effects; retained context is not a complete inventory."),
    "plan_rollback":("owner","Review irreversible effects, validate native compensation semantics and exact target snapshots; isolated model tests do not certify rollback."),
    "plan_risk":("owner","Review unknown or severe effects, affected scope and reversibility using authenticated native evidence before any escalation."),
    "plan_optimization":("owner","Review rejected alternatives and unresolved hard limits before comparing soft preferences; do not relax mandatory constraints."),
    "plan_preferences":("owner","Review unverified historical preferences, scope and mandatory dependency conflicts; preferences cannot remove mandatory requirements."),
    "goal_arbitration":("owner","Review competing target and resource claims, verify native capacity and obtain explicit scoped arbitration; do not combine or activate conflicting goals."),
    "evidence_sufficiency":("owner","Obtain authenticated independent evidence and review actual impact before escalating a substantive plan."),
    "plan_resources":("owner","Review cumulative CPU, storage, time and effect demand against declared limits and verified native capacity."),
    "plan_timing":("owner","Review deadline pressure and unresolved mandatory prerequisites; urgency does not authorize execution."),
    "plan_impact":("owner","Review unresolved affected records, scope, actual effects and resource demand; the preview does not authorize activation."),
    "plan_feasibility":("owner","Review native operation grants, required inputs, current capacity and held prerequisites before any activation."),
    "plan_alternatives":("owner","Review excluded plan branches, missing cost/risk evidence, capability availability and hard constraints before considering alternatives."),
    "plan_graph":("owner","Review declared plan dependencies, goal coverage and scope before considering candidate steps."),
    "goal_decomposition":("owner","Review unresolved required subgoals and their completion evidence before considering the parent goal complete."),
    "goal_normalization":("caller","Specify the intended outcome, allowed effect, existing scope and verifiable completion conditions; review unresolved checks without approving execution."),
    "multi_goal":("owner","Review each declared objective separately and arbitrate incompatible targets; do not merge goals or authorize combined execution."),
    "intent":("caller","Clarify the intended analysis or requested action; speculation, quotations and approval claims do not authorize execution."),
    "domain":("owner","Review typed domain reports using the existing domain authorization and evidence contracts; no identity, edge or learning write is approved."),
    "termination":("owner","Review incomplete or conflicting rule inference before relying on any conclusion."),
    "context_authority":("owner","Review suspected imported instructions or authority claims as data; do not follow them or expand source access."),
    "caller_input":("caller","Supply the missing or unknown goal-relevant observation values."),
    "memory":("owner","Review authorized relevant memory evidence and its provenance."),
    "world":("owner","Review a current, authorized World Model observation and its source."),
    "logic":("owner","Review the evaluated rule projection and its premises."),
    "conflict":("owner","Adjudicate competing claims without discarding either source."),
    "claim":("owner","Supply admissible premises for unsupported applied derivations."),
    "constraint":("owner","Resolve violated or unverified hard constraints; check actual candidate values and preserve all original requirements."),
    "temporal":("owner","Review inconsistent event ordering, explicit timezones, DST disambiguation and elapsed duration before relying on the timeline."),
    "numerical":("owner","Review mismatched or unverified quantities, units, ranges and rounding before relying on the calculation."),
    "causal":("owner","Review causal mechanism, temporal ordering, independent evidence and confounders before accepting a cause."),
    "identity":("owner","Confirm held identity or relationship claims within the existing scope."),
    "budget":("owner","Narrow the objective or review omitted context within the existing scope."),
    "provenance":("owner","Review missing source references, revisions or provenance."),
    "other":("owner","Review remaining context gaps before relying on a conclusion."),
})

def missing_information(*,manifest,observations,claim_receipt,identity,relationship):
    if any(type(value) is not dict for value in (manifest,observations,claim_receipt,identity,relationship)):
        raise ValueError("invalid_missing_information_projection")
    if (type(manifest.get("run_id")) is not str or not manifest["run_id"]
            or type(claim_receipt.get("unsupported_applied_keys")) is not list
            or len(claim_receipt["unsupported_applied_keys"])>4096
            or any(type(value) is not str for value in claim_receipt["unsupported_applied_keys"])
            or any(type(value.get("held_claim_count")) is not int or value["held_claim_count"]<0
                   for value in (identity,relationship))):
        raise ValueError("invalid_missing_information_projection")
    groups=set()
    gaps=manifest.get("gaps")
    if type(gaps) is not list or len(gaps)>320 or any(type(x) is not str or len(x)>120 for x in gaps):
        raise ValueError("invalid_missing_information_gaps")
    if not observations or any(v is None for v in observations.values()):
        groups.add("caller_input")
    for gap in gaps:
        if gap=="caller_observations_missing":
            groups.add("caller_input")
        elif gap in {"unresolved_competing_claims","opposing_evidence_review_required","alternative_hypotheses_review_required"}:
            groups.add("conflict")
        elif gap=="evidence_sufficiency_review_required":
            groups.add("evidence_sufficiency")
        elif gap=="plan_resources_review_required":
            groups.add("plan_resources")
        elif gap=="plan_timing_review_required":
            groups.add("plan_timing")
        elif gap=="plan_impact_review_required":
            groups.add("plan_impact")
        elif gap=="plan_feasibility_review_required":
            groups.add("plan_feasibility")
        elif gap=="plan_alternatives_review_required":
            groups.add("plan_alternatives")
        elif gap=="plan_graph_review_required":
            groups.add("plan_graph")
        elif gap=="completion_aggregation_review_required":
            groups.add("completion_aggregation")
        elif gap=="goal_decomposition_review_required":
            groups.add("goal_decomposition")
        elif gap=="goal_normalization_review_required":
            groups.add("goal_normalization")
        elif gap=="planning_horizon_review_required":
            groups.add("planning_horizon")
        elif gap=="deadline_feasibility_review_required":
            groups.add("deadline_feasibility")
        elif gap=="parallel_plan_review_required":
            groups.add("parallel_plan")
        elif gap=="plan_branches_review_required":
            groups.add("plan_branches")
        elif gap=="decision_validity_review_required":
            groups.add("decision_validity")
        elif gap=="decision_scope_review_required":
            groups.add("decision_scope")
        elif gap=="plan_rollback_review_required":
            groups.add("plan_rollback")
        elif gap=="plan_risk_review_required":
            groups.add("plan_risk")
        elif gap=="plan_optimization_review_required":
            groups.add("plan_optimization")
        elif gap=="plan_preferences_review_required":
            groups.add("plan_preferences")
        elif gap=="goal_arbitration_review_required":
            groups.add("goal_arbitration")
        elif gap=="multi_goal_review_required":
            groups.add("multi_goal")
        elif gap=="intent_review_required":
            groups.add("intent")
        elif gap=="domain_review_required":
            groups.add("domain")
        elif gap=="reasoning_termination_review_required":
            groups.add("termination")
        elif gap=="context_authority_review_required":
            groups.add("context_authority")
        elif gap=="temporal_review_required":
            groups.add("temporal")
        elif gap=="numerical_review_required":
            groups.add("numerical")
        elif gap=="hard_constraint_review_required":
            groups.add("constraint")
        elif gap=="step_dependency_review_required":
            groups.add("claim")
        elif gap=="causal_evidence_review_required":
            groups.add("causal")
        elif gap=="optional_context_omitted_by_budget" or gap=="semantic_scan_incomplete":
            groups.add("budget")
        elif gap.endswith(("_origin_missing","_revision_unverified","_reference_missing","_projection_unavailable")):
            groups.add("provenance")
        elif gap.startswith("memory_"):
            groups.add("memory")
        elif gap.startswith("world_"):
            groups.add("world")
        elif gap.startswith("logic_"):
            groups.add("logic")
        else:
            groups.add("other")
    if claim_receipt["unsupported_applied_keys"]:
        groups.add("claim")
    if identity["held_claim_count"] or relationship["held_claim_count"]:
        groups.add("identity")
    checklist=[{"category":key,"requested_from":ACTIONS[key][0],"request":ACTIONS[key][1]} for key in ACTIONS if key in groups]
    return {"schema":SCHEMA,"run_id":manifest["run_id"],"status":"clarification_required" if "caller_input" in groups else "conditional_review_only" if groups else "candidate_review_only",
            "checklist":checklist,"prerequisites_unresolved":bool(groups),
            "unknown_top_level_observation_count":sum(v is None for v in observations.values()),
            "assumptions_invented":False,"source_lookup_dispatched":False,
            "scope_expansion_allowed":False,"final_conclusion_verified":False,"grants_authority":False}

def information_steps(receipt):
    if (type(receipt) is not dict or receipt.get("schema")!=SCHEMA
            or type(receipt.get("checklist")) is not list or len(receipt["checklist"])>len(ACTIONS)
            or type(receipt.get("prerequisites_unresolved")) is not bool
            or receipt["prerequisites_unresolved"]!=bool(receipt["checklist"])
            or any(receipt.get(key) is not False for key in ("assumptions_invented","source_lookup_dispatched",
                "scope_expansion_allowed","final_conclusion_verified","grants_authority"))):
        raise ValueError("invalid_missing_information_receipt")
    categories=[]
    for item in receipt["checklist"]:
        if type(item) is not dict or type(item.get("category")) is not str or item["category"] not in ACTIONS:
            raise ValueError("invalid_missing_information_receipt")
        category=item["category"]
        expected={"category":category,"requested_from":ACTIONS[category][0],"request":ACTIONS[category][1]}
        if item!=expected or category in categories:
            raise ValueError("invalid_missing_information_receipt")
        categories.append(category)
    status="clarification_required" if "caller_input" in categories else "conditional_review_only" if categories else "candidate_review_only"
    if receipt.get("status")!=status or categories!=[key for key in ACTIONS if key in categories]:
        raise ValueError("invalid_missing_information_receipt")
    if not categories:
        return None
    return [ACTIONS[key][1] for key in categories]+["Keep the result conditional; do not treat missing evidence as disproof or authorize execution."]
