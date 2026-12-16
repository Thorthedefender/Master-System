"""PR37-105: native non-authorizing preflight of declared plan steps."""
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_constraint_verification import projection
from services.system.msc_master_capabilities import REGISTRY

SCHEMA = "MSC-PLAN-FEASIBILITY-1.0"

def assess(goal, observations, constraints, scoped, facts):
    graph = validate(goal, observations, constraints, scoped)
    rows = {}
    required = set(graph["required_closure"])
    steps = {row["id"]: row for row in graph["steps"]}
    for key in graph["order"]:
        step = steps[key]
        blockers = []
        capability = REGISTRY.by_id.get(step["capability_id"])
        if capability is None:
            blockers.append("step_operation_unbound" if step["capability_id"] is None else "unknown_capability")
        elif capability.lifecycle != "active":
            blockers.append("retired_capability")
        elif capability.revision != step["capability_revision"]:
            blockers.append("capability_revision_mismatch")
        else:
            blockers.append("live_capability_unverified")
            if capability.method != "GET":
                blockers.append("write_requires_native_approval")
        if scoped is not True:
            blockers.append("scope_not_admitted")
        if graph["review_hold"]:
            blockers.append("goal_or_scope_held")
        estimates = {}
        for field in ("cost_ref", "risk_ref"):
            ref = step[field]
            if ref is None or ref not in observations or ref not in facts or facts[ref] is None or canonical(facts[ref]) != canonical(observations[ref]):
                blockers.append("missing_or_changed_" + field)
                estimates[field] = None
            else:
                estimates[field] = digest(facts[ref])
        # Legacy cognitive admission is not authenticated operation permission.
        # Never infer capacity from caller costs or boot-time catalog evidence.
        blockers.extend(("authenticated_step_grant_missing", "required_input_contract_missing",
                         "live_resource_capacity_unverified"))
        held_deps = [dep for dep in step["depends_on"] if rows[dep]["review_hold"]]
        if held_deps:
            blockers.append("prerequisite_held")
        rows[key] = {"step_id": key, "required_for_plan": key in required,
                     "capability_id": step["capability_id"], "capability_revision": step["capability_revision"],
                     "catalog_descriptor_matched": capability is not None and capability.lifecycle == "active" and capability.revision == step["capability_revision"],
                     "estimate_reference_digests": estimates, "held_prerequisites": held_deps,
                     "blockers": sorted(set(blockers)), "review_hold": bool(blockers),
                     "grant_verified": False, "inputs_verified": False, "capacity_verified": False,
                     "live_capability_verified": False, "dispatch_allowed": False}
    held = [key for key in graph["order"] if key in required and rows[key]["review_hold"]]
    result = {"schema": SCHEMA, "declared": graph["declared"], "request_sha256": graph["request_sha256"],
              "graph_sha256": graph.get("graph_sha256"), "steps": list(rows.values()),
              "mandatory_held_steps": held, "review_hold": bool(held),
              "actual_feasibility_verified": False, "activation_allowed": False, "grants_authority": False}
    return {**result, "receipt_sha256": digest(result)}

def verify_cycle_feasibility(cycle):
    ev = cycle["evidence"]
    expected = assess(cycle["goal"], cycle["observations"], cycle["constraints"],
                      cycle["context_manifest"]["scope_admission_checked"],
                      projection(cycle["logic"], ev, cycle["contradiction_graph"], cycle["observations"]))
    if canonical(expected) != canonical(ev["plan_feasibility"]):
        raise ValueError("plan_feasibility_receipt_mismatch")
    return expected
