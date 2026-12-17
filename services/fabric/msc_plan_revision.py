"""PR37-106: immutable candidate revision and explicit supersession receipts."""
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest

SCHEMA = "MSC-PLAN-REVISION-1.0"
IMPACT_SCHEMA = "MSC-PLAN-REVISION-2.0"
REASONS = frozenset({"goal_contract_changed", "constraint_changed", "graph_changed",
                     "evidence_changed", "candidate_changed", "impact_changed", "resources_changed", "timing_changed", "preferences_changed", "optimization_changed", "risk_changed", "rollback_changed", "horizon_changed"})
MATERIAL = {"goal_contract_changed":"goal_contract_sha256", "constraint_changed":"constraints_sha256",
            "graph_changed":"graph_sha256", "evidence_changed":"preflight_sha256",
            "candidate_changed":"candidate_plan_sha256","impact_changed":"impact_sha256","resources_changed":"resources_material_sha256","timing_changed":"timing_material_sha256","preferences_changed":"preferences_material_sha256","optimization_changed":"optimization_material_sha256","risk_changed":"risk_material_sha256","rollback_changed":"rollback_material_sha256","horizon_changed":"horizon_material_sha256"}

def snapshot(cycle):
    ev = cycle["evidence"]
    ctx = cycle["runtime_context"]
    graph = ev["plan_graph"]
    # Avoid volatile run IDs and request IDs in the material preflight comparison.
    preflight = {k:v for k,v in ev["plan_feasibility"].items()
                 if k not in ("receipt_sha256", "request_sha256")}
    result = {"schema":SCHEMA, "cycle_id":cycle["cycle_id"], "run_id":ctx["run_id"],
              "declared":graph["declared"], "scope_admitted":cycle["context_manifest"]["scope_admission_checked"],
              "scope_sha256":digest({k:ctx[k] for k in ("project","principal","policy_revision")}),
              "objective_sha256":digest(cycle["goal"]),
              "goal_contract_sha256":digest(cycle["observations"].get("goal_contract")),
              "constraints_sha256":digest(cycle["constraints"]),
              "graph_sha256":graph.get("graph_sha256"),
              "alternatives_sha256":digest(ev["plan_alternatives"]),
              "feasibility_sha256":digest(ev["plan_feasibility"]),
              "preflight_sha256":digest(preflight),
              "candidate_plan_sha256":digest(cycle["candidate_plan"]),
              "revision_kind":"candidate_only", "execution_allowed":False, "grants_authority":False}
    if "plan_impact" in ev:
        result["schema"]=IMPACT_SCHEMA
        # Exclude the full request hash from material preview comparison only.
        material={k:v for k,v in ev["plan_impact"].items() if k not in ("request_sha256","preview_sha256")}
        result["impact_sha256"]=digest(material)
        result["impact_receipt_sha256"]=digest(ev["plan_impact"])
    if "plan_timing" in ev:
        result["timing_receipt_sha256"]=digest(ev["plan_timing"])
        if "plan_resources" in ev and ev["plan_timing"].get("declared"):
            result["timing_material_sha256"]=digest({k:v for k,v in ev["plan_timing"].items() if k not in ("request_sha256","timing_sha256","as_of")})
    if "plan_resources" in ev:
        result["resources_receipt_sha256"]=digest(ev["plan_resources"])
        if ev["plan_resources"].get("declared"):
            result["resources_material_sha256"]=digest({k:v for k,v in ev["plan_resources"].items() if k not in ("request_sha256","resource_sha256")})
    if "evidence_sufficiency" in ev:
        result["evidence_sufficiency_sha256"]=digest(ev["evidence_sufficiency"])
    if "goal_arbitration" in ev:
        result["goal_arbitration_sha256"]=digest(ev["goal_arbitration"])
    if "plan_preferences" in ev:
        result["preferences_receipt_sha256"]=digest(ev["plan_preferences"])
        if ev["plan_preferences"].get("declared"):
            result["preferences_material_sha256"]=digest(ev["plan_preferences"])
    if "plan_optimization" in ev:
        result["optimization_receipt_sha256"]=digest(ev["plan_optimization"])
        if ev["plan_optimization"].get("declared"):
            result["optimization_material_sha256"]=digest(ev["plan_optimization"])
    if "plan_risk" in ev:
        result["risk_receipt_sha256"]=digest(ev["plan_risk"])
        if ev["plan_risk"].get("declared"):
            result["risk_material_sha256"]=digest({k:v for k,v in ev["plan_risk"].items() if k not in ("impact_sha256","risk_sha256")})
    if "plan_rollback" in ev:
        result["rollback_receipt_sha256"]=digest(ev["plan_rollback"])
        if ev["plan_rollback"].get("declared"):
            result["rollback_material_sha256"]=digest({k:v for k,v in ev["plan_rollback"].items() if k not in ("risk_sha256","rollback_sha256")})
    if "decision_scope" in ev:
        result["decision_scope_sha256"]=digest(ev["decision_scope"])
    if "decision_validity" in ev:
        result["decision_validity_sha256"]=digest(ev["decision_validity"])
    if "plan_branches" in ev:
        result["branch_receipt_sha256"]=digest(ev["plan_branches"])
    if "parallel_plan" in ev:
        result["parallel_receipt_sha256"]=digest(ev["parallel_plan"])
    if "deadline_feasibility" in ev:
        result["deadline_feasibility_sha256"]=digest(ev["deadline_feasibility"])
    if "planning_horizon" in ev:
        result["horizon_receipt_sha256"]=digest(ev["planning_horizon"])
        if ev["planning_horizon"].get("declared"):
            result["horizon_material_sha256"]=digest({k:v for k,v in ev["planning_horizon"].items() if k!="horizon_sha256"})
    if "plan_expected_effects" in cycle["observations"]:
        result["expected_effects_sha256"]=digest(cycle["observations"]["plan_expected_effects"])
    if "completion_aggregation" in ev:
        result["completion_aggregation_sha256"]=digest(ev["completion_aggregation"])
    if "manual_handoff" in ev:
        result["manual_handoff_sha256"]=digest(ev["manual_handoff"])
    if "planning_replay" in ev:
        result["planning_replay_sha256"]=digest(ev["planning_replay"])
    return {**result, "revision_sha256":digest(result)}

def verify_cycle_plan_revision(cycle):
    expected = snapshot(cycle)
    if canonical(expected) != canonical(cycle["evidence"]["plan_revision"]):
        raise ValueError("plan_revision_receipt_mismatch")
    return expected

def supersede(previous, current, reason):
    if type(reason) is not str or reason not in REASONS:
        raise ValueError("invalid_plan_change_reason")
    a, b = verify_cycle_plan_revision(previous), verify_cycle_plan_revision(current)
    if (not a["declared"] or not b["declared"] or a["scope_admitted"] is not True
        or b["scope_admitted"] is not True or a["cycle_id"] == b["cycle_id"]
        or a["scope_sha256"] != b["scope_sha256"] or a["objective_sha256"] != b["objective_sha256"]):
        raise ValueError("incompatible_plan_revisions")
    changed = sorted(key for key in MATERIAL.values() if a.get(key) != b.get(key))
    if MATERIAL[reason] not in changed:
        raise ValueError("plan_change_reason_not_supported")
    result = {"schema":"MSC-PLAN-SUPERSESSION-1.0", "previous_cycle_id":a["cycle_id"],
              "current_cycle_id":b["cycle_id"], "previous_revision":a["revision_sha256"],
              "current_revision":b["revision_sha256"], "change_reason":reason,
              "changed_fields":changed, "previous_approval_reusable":False,
              "fresh_approval_required":True, "execution_allowed":False, "grants_authority":False}
    if "planning_horizon" in previous["evidence"] and "planning_horizon" in current["evidence"]:
        from services.fabric.msc_planning_horizon import expansion
        result["continuation_checkpoint"]=expansion(previous,current)
    return {**result, "supersession_sha256":digest(result)}

def require_pinned_revision(cycle, expected_digest):
    # For future dispatch integration: matching content is necessary, not permission.
    revision = verify_cycle_plan_revision(cycle)
    if type(expected_digest) is not str or expected_digest != revision["revision_sha256"]:
        raise ValueError("plan_revision_pin_mismatch")
    return {"revision_sha256":expected_digest, "pin_matched":True,
            "execution_allowed":False, "grants_authority":False}
