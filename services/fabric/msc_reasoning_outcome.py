"""PR37-098: fixed, privacy-minimized diagnostic codes for reasoning responses."""
import sqlite3
from services.fabric.msc_context_manifest import ContextHold
from services.fabric.msc_reasoning_deadline import ReasoningTimeout
from services.system.msc_master_compatibility import CompatibilityError
from services.system.msc_master_write_arbitration import WriteConflict

SCHEMA="MSC-REASONING-OUTCOME-1.0"
# Stable error names preserve existing client handling; outcome_code is finer.
POLICY={
    "missing_context":(409,"reasoning_context_incomplete","Review missing authorized evidence and submit a fresh request."),
    "conflicting_evidence":(409,"reasoning_context_incomplete","Arbitrate competing evidence before starting a fresh run."),
    "source_invalidated":(409,"reasoning_context_incomplete","Revalidate source access and obtain a fresh authorized evidence snapshot."),
    "model_unavailable":(409,"reasoning_context_incomplete","Review the configured reasoning model and its availability."),
    "timeout":(409,"reasoning_deadline_exceeded","Review the reasoning budget; use a fresh run rather than resuming partial state."),
    "scope_denied":(403,"reasoning_scope_denied","Check the existing scope authorization requirements."),
    "contract_mismatch":(409,"incompatible_contract","Check the supported reasoning request contract."),
    "write_conflict":(409,"write_ownership_conflict","Review competing native operations before submitting a fresh request."),
    "malformed_request":(400,"invalid_brain_request","Correct the request framing, schema or input values."),
    "verification_failed":(409,"reasoning_verification_failed","Review the failed verification before attempting a fresh run."),
    "resource_unavailable":(503,"brain_runtime_error","Check native service and storage availability."),
    "runtime_failed":(500,"brain_runtime_error","Review native service diagnostics using authorized operational access."),
}
CONFLICT_GAPS=frozenset({"unresolved_competing_claims","reasoning_conflict","multi_goal_review_required"})
SOURCE_GAPS=frozenset({"retained_memory_withdrawn_or_revised","retained_association_withdrawn_or_revised",
    "retained_world_unavailable","retained_world_revision_changed","retained_world_withdrawn_or_stale",
    "retained_world_revision_unavailable","retained_rule_revision_changed","native_source_revalidation_unavailable",
    "native_source_dependency_receipt_mismatch","replay_source_dependencies_invalidated",
    "native_source_explicitly_withdrawn","native_source_withdrawal_history_gap","native_source_reverse_index_changed","native_domain_evidence_changed","reasoning_scope_grant_changed"})
MODEL_GAPS=frozenset({"configured_reasoning_model_unavailable","reasoning_model_adapter_unavailable",
    "reasoning_model_capability_mismatch","invalid_reasoning_fallback_configuration","reasoning_fallback_exhausted"})
# Never copy exception messages or caller-provided gap names to a response.
MALFORMED_CODES=frozenset({"invalid_reasoning_intent_request","invalid_multi_goal_request","invalid_multi_goal_count",
    "invalid_expected_effects","invalid_expected_effect_step","invalid_expected_effect_target","incomplete_expected_effect_targets","expected_effect_target_cap_exceeded","invalid_planning_horizon","invalid_plan_access","invalid_plan_access_step","invalid_plan_access_key","empty_plan_access_claim","invalid_plan_branches","invalid_plan_branch_count","invalid_plan_branch","invalid_plan_branch_predicate","invalid_plan_branch_steps","invalid_decision_validity","invalid_plan_targets","invalid_plan_target_budget","invalid_plan_target_step","invalid_plan_rollback","invalid_plan_rollback_count","invalid_plan_rollback_step","invalid_plan_risk","invalid_plan_risk_count","invalid_plan_risk_step","invalid_plan_limits","invalid_plan_preferences","invalid_plan_preference_count","invalid_plan_preference","invalid_goal_resource_claims","invalid_goal_resource_count","invalid_goal_resource","invalid_goal_resource_claim","invalid_goal_context_fields","invalid_goal_context_identity","invalid_goal_context_references","invalid_goal_target_projection",
    "invalid_domain_request","unsupported_reasoning_domain","invalid_domain_input_fields","invalid_domain_input_value",
    "self_referential_domain_edge","invalid_goal_contract","invalid_goal_completion_checks","invalid_goal_completion_check",
    "duplicate_goal_completion_check","goal_decomposition_requires_explicit_root","invalid_goal_decomposition",
    "invalid_plan_resources","invalid_plan_resource_vector","invalid_plan_resource_quantity","invalid_plan_resource_steps","invalid_plan_resource_step","invalid_plan_timing","invalid_plan_deadline_count","invalid_plan_deadline_entry","invalid_plan_deadline","invalid_goal_node_count","invalid_goal_node","orphan_goal_node","cyclic_goal_hierarchy","goal_hierarchy_depth_budget","plan_graph_requires_goal_contract","invalid_plan_graph","plan_graph_step_budget",
    "invalid_plan_entry_steps","invalid_plan_step","invalid_plan_step_reference","invalid_plan_capability_reference",
    "invalid_plan_estimate_reference","plan_graph_edge_budget","missing_plan_prerequisite","plan_entry_has_prerequisites",
    "cyclic_plan_graph","unreachable_plan_step","plan_required_step_missing","required_goal_plan_step_missing"})
SAFE_STAGES=frozenset({"context","inference","verification","disposition","total"})

def classify(exc,phase):
    if isinstance(exc,ReasoningTimeout):
        return "timeout"
    if isinstance(exc,ContextHold):
        gaps=set(exc.gaps)
        if gaps & SOURCE_GAPS: return "source_invalidated"
        if gaps & CONFLICT_GAPS: return "conflicting_evidence"
        if gaps & MODEL_GAPS: return "model_unavailable"
        return "missing_context"
    if isinstance(exc,PermissionError): return "scope_denied"
    if isinstance(exc,CompatibilityError): return "contract_mismatch"
    if isinstance(exc,WriteConflict): return "write_conflict"
    if isinstance(exc,(sqlite3.Error,OSError)): return "resource_unavailable"
    if isinstance(exc,(ValueError,TypeError)):
        if phase=="request" or (len(exc.args)==1 and type(exc.args[0]) is str and exc.args[0] in MALFORMED_CODES):
            return "malformed_request"
        return "verification_failed"
    return "runtime_failed"

def failure(exc,phase):
    code=classify(exc,phase)
    status,error,guidance=POLICY[code]
    body={"schema":SCHEMA,"ok":False,"error":error,"outcome_code":code,"recovery_guidance":guidance,
        "candidate_completed":False,"final_conclusion_verified":False,"external_execution_allowed":False,
        "dispatch_performed":False,"automatic_retry_allowed":False,"prior_internal_effects_possible":phase!="request",
        "grants_authority":False}
    if code=="timeout":
        stage=exc.stage
        body["stage"]=stage if type(stage) is str and stage in SAFE_STAGES else "unknown"
        body["status"]="incomplete"
    if code=="write_conflict":
        body["mutation_held"]=True
    return status,body

def success(result):
    """Completed candidates can still be held; no raw reasoning in this receipt."""
    cycle=result["cycle"]
    ev=cycle["evidence"]
    count=cycle["contradiction_graph"]["count"]
    conflicts=ev["multi_goal_context"]["conflicts"]
    independent=ev["multi_goal_context"].get("independent_inference",{})
    arbitration=ev.get("goal_arbitration",{})
    missing=ev["missing_information"]["prerequisites_unresolved"]
    permitted=ev["abstention"]["candidate_review_permitted"]
    if (type(count) is not int or count<0 or type(conflicts) is not list
            or type(independent) is not dict or type(arbitration) is not dict
            or type(independent.get("cross_goal_conflicts",[])) is not list
            or type(arbitration.get("conflicts",[])) is not list
            or type(missing) is not bool or type(permitted) is not bool):
        raise ValueError("invalid_reasoning_outcome_receipt")
    if (count or conflicts or independent.get("cross_goal_conflicts") or arbitration.get("conflicts")):
        code="conflicting_evidence"
    elif missing:
        code="missing_context"
    elif not permitted:
        code="review_held"
    else:
        code="candidate_review_only"
    result={"schema":SCHEMA,"outcome_code":code,"candidate_completed":True,
        "final_conclusion_verified":False,"external_execution_allowed":False,"grants_authority":False}
    if "decision_outcome" in ev:
        from services.fabric.msc_decision_outcomes import verify_cycle_outcome
        result["decision_outcome"]=verify_cycle_outcome(cycle)["outcome"]
    return result
