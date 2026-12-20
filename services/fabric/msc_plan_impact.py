"""PR37-107: deterministic, side-effect-free declared-plan impact preview."""
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_plan_feasibility import assess
from services.fabric.msc_plan_alternatives import estimates
from services.fabric.msc_numerical_verification import Unverified
from services.fabric.msc_constraint_verification import projection, check
from services.fabric.msc_plan_resources import parse as resource_parse,aggregate as resource_aggregate
from services.system.msc_master_capabilities import REGISTRY

SCHEMA = "MSC-PLAN-IMPACT-1.0"

def preview(goal, observations, constraints, scoped, facts):
    graph = validate(goal, observations, constraints, scoped)
    preflight = assess(goal, observations, constraints, scoped, facts)
    result = {"schema":SCHEMA,"declared":graph["declared"],"request_sha256":graph["request_sha256"],
              "graph_sha256":graph.get("graph_sha256"),"scope":"legacy-shared",
              "scope_admitted":scoped is True,"project_isolation_verified":False,
              "preview_only":True,"dispatch_performed":False,"mutation_performed":False,
              "actual_effect_verified":False,"execution_allowed":False,"grants_authority":False,
              "steps":[],"variants":[],"review_hold":False}
    if not graph["declared"]:
        return {**result,"preview_sha256":digest(result)}
    steps = {row["id"]:row for row in graph["steps"]}
    status = {row["step_id"]:row for row in preflight["steps"]}
    reported = {k:v for k,v in observations.items() if k in facts and canonical(v)==canonical(facts[k])}
    constraint = check(constraints,facts)
    resource_contract=resource_parse(observations,graph)
    for key in graph["order"]:
        step, gate = steps[key], status[key]
        cap = REGISTRY.by_id.get(step["capability_id"]) if gate["catalog_descriptor_matched"] else None
        effect = ("unknown" if cap is None else "declared_read" if cap.method=="GET" else "potential_mutation")
        blockers = set(gate["blockers"]) | {"target_records_unverified","actual_effect_unverified","resource_demand_unverified"}
        if constraint["review_hold"]:
            blockers.add("constraints_violated_or_unverified")
        try:
            estimate = estimates((key,),steps,reported)
        except Unverified as exc:
            estimate = None
            blockers.add(str(exc))
        envelope=resource_aggregate([key],*resource_contract) if resource_contract is not None else None
        if envelope is not None and envelope["review_hold"]:
            blockers.add("reported_step_resource_envelope_held")
        risk_floor="high" if effect=="potential_mutation" else "moderate" if effect=="declared_read" else "unknown"
        result["steps"].append({"step_id":key,"required":gate["required_for_plan"],
            "depends_on":step["depends_on"],"capability_id":step["capability_id"],
            "catalog_method":cap.method if cap else None,"catalog_route":cap.route if cap else None,
            "declared_effect":effect,"affected_record_count":None,"affected_scope_verified":False,
            "prerequisite_stores":list(cap.prerequisites) if cap else [],
            "reported_estimate":estimate,"reported_resource_envelope":envelope,
            "minimum_catalog_risk_tier":risk_floor,"estimate_source_authenticated":False,
            "resource_demand_verified":False,
            "blockers":sorted(blockers),"review_hold":True})
    for label, ids in (("mandatory_closure",graph["required_closure"]),("all_declared_steps",graph["order"])):
        selected=[row for row in result["steps"] if row["step_id"] in ids]
        blockers={reason for row in selected for reason in row["blockers"]}
        try:
            estimate=estimates(tuple(ids),steps,reported)
        except Unverified as exc:
            estimate=None
            blockers.add(str(exc))
        envelope=resource_aggregate(ids,*resource_contract) if resource_contract is not None else None
        if envelope is not None and envelope["review_hold"]:
            blockers.add("reported_variant_resource_envelope_held")
        writes=[r["step_id"] for r in selected if r["declared_effect"]=="potential_mutation"]
        result["variants"].append({"kind":label,"step_ids":list(ids),
            "step_count":len(ids),"potential_mutation_steps":sum(r["declared_effect"]=="potential_mutation" for r in selected),
            "unknown_effect_steps":sum(r["declared_effect"]=="unknown" for r in selected),
            "affected_record_count":None,"reported_estimate":estimate,
            "reported_resource_envelope":envelope,
            "potential_write_step_ids":writes,
            "referenced_prerequisite_stores":sorted(set(store for row in selected for store in row["prerequisite_stores"])),
            "scope_impact_authenticated":False,
            "blockers":sorted(blockers),"actual_impact_verified":False,"review_hold":True})
    result["review_hold"]=True
    mandatory,full=result["variants"]
    # Show the *additional* unapproved effects of selecting optional steps.
    extra=sorted(set(full["step_ids"])-set(mandatory["step_ids"]))
    result["optional_impact_delta"]={"additional_step_ids":extra,
        "additional_potential_mutation_steps":[x for x in full["potential_write_step_ids"] if x in extra],
        "additional_prerequisite_stores":sorted(set(full["referenced_prerequisite_stores"])-set(mandatory["referenced_prerequisite_stores"])),
        "estimated_effect_is_reported_only":True,"actual_effect_verified":False,"review_hold":True}
    return {**result,"preview_sha256":digest(result)}

def verify_cycle_impact(cycle):
    ev=cycle["evidence"]
    expected=preview(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if canonical(expected)!=canonical(ev["plan_impact"]):
        raise ValueError("plan_impact_receipt_mismatch")
    return expected
