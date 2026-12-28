"""PR37-143: fixed, scoped, non-authorizing recovery choices."""
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_missing_information import ACTIONS

SCHEMA="MSC-MANUAL-HANDOFF-1.0"
# Never copy arbitrary blocker text, routes, grant tokens or observation values.
STEP_ACTIONS={
 "step_operation_unbound":"bind_supported_capability",
 "unknown_capability":"bind_supported_capability",
 "retired_capability":"bind_active_capability",
 "capability_revision_mismatch":"refresh_capability_revision",
 "live_capability_unverified":"verify_native_availability",
 "write_requires_native_approval":"obtain_native_operation_approval",
 "authenticated_step_grant_missing":"obtain_scoped_native_operation_grant",
 "required_input_contract_missing":"review_required_input_contract",
 "live_resource_capacity_unverified":"verify_native_capacity",
 "scope_not_admitted":"review_existing_scope",
 "goal_or_scope_held":"clarify_goal_and_scope",
 "missing_or_changed_cost_ref":"verify_cost_estimate",
 "missing_or_changed_risk_ref":"verify_risk_estimate",
 "prerequisite_held":"resolve_held_prerequisite",
}
CHOICES={
 "supply_admissible_evidence":"Supply missing evidence through the existing authorized input path, then create a fresh candidate.",
 "narrow_candidate":"Propose a smaller candidate within the current scope without removing mandatory requirements.",
 "defer_review":"Defer review until prerequisites can be verified; do not retry an uncertain effect.",
 "request_scoped_grant":"Ask the authorized operator to provision an exact operation grant through the existing policy mechanism. Do not paste secrets into the goal.",
 "reconcile_effects":"Obtain independent native effect evidence before retry, compensation or continuation.",
 "cancel_review":"Use the authorized cancellation path; cancellation does not undo external effects.",
}

def assess(ev,scoped):
    info=ev["missing_information"]
    graph=ev["plan_graph"]
    preview=ev["decision_scope"]
    steps={r["id"]:r for r in graph["steps"]}
    required=set(graph["required_closure"])
    checklist=[]
    seen=set()
    for row in info["checklist"]:
        key=row["category"]
        if key not in ACTIONS or key in seen or (row["requested_from"],row["request"])!=ACTIONS[key]:
            raise ValueError("manual_handoff_checklist_invalid")
        seen.add(key)
        checklist.append({"category":key,"requested_from":ACTIONS[key][0],"request":ACTIONS[key][1]})
    if bool(checklist)!=(info["prerequisites_unresolved"] is True):
        raise ValueError("manual_handoff_checklist_mismatch")
    actions=[]
    for row in ev["plan_feasibility"]["steps"]:
        key=row["step_id"]
        if key not in steps or type(row["blockers"]) is not list or len(row["blockers"])>32:
            raise ValueError("manual_handoff_step_invalid")
        for blocker in row["blockers"]:
            actions.append({"step_id":key,"mandatory":key in required,
                "blocker":blocker if blocker in STEP_ACTIONS else "unclassified_native_blocker",
                "required_action":STEP_ACTIONS.get(blocker,"review_native_prerequisite")})
    choices=set()
    if checklist or actions:
        choices.update(("supply_admissible_evidence","defer_review","cancel_review"))
        if scoped is True and graph["declared"]:
            choices.add("narrow_candidate")
        if any(r["required_action"] in ("obtain_scoped_native_operation_grant","obtain_native_operation_approval") for r in actions):
            choices.add("request_scoped_grant")
        if seen.intersection({"plan_rollback","completion_aggregation","decision_scope","plan_risk"}):
            choices.add("reconcile_effects")
    result={"schema":SCHEMA,"handoff_required":bool(checklist or actions),"scope_admitted":scoped is True,
        "graph_sha256":graph.get("graph_sha256"),"prerequisites":checklist,"step_actions":actions,
        "recovery_choices":[{"id":k,"description":CHOICES[k],"automatic_action":False} for k in sorted(choices)],
        "scope_preview":{"declared_step_count":len(steps),"mandatory_step_count":len(required),
            "requested_distinct_record_count":preview["requested_distinct_count"] if scoped is True else None,
            "declared_record_cap":preview["maximum_records"] if scoped is True else None,
            "actual_affected_record_count":None,"actual_effect_verified":False},
        "raw_credentials_requested":False,"scope_expansion_allowed":False,
        "owner_identity_verified":False,"execution_allowed":False,"grants_authority":False}
    return {**result,"handoff_sha256":digest(result)}

def verify_cycle_handoff(cycle):
    ev=cycle["evidence"]
    expected=assess(ev,cycle["context_manifest"]["scope_admission_checked"])
    if canonical(expected)!=canonical(ev["manual_handoff"]):
        raise ValueError("manual_handoff_receipt_mismatch")
    return expected
