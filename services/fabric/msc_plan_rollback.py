"""PR37-120: non-authorizing compensation review and isolated model verification."""
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_plan_risk import assess as assess_risk
from services.fabric.msc_constraint_verification import projection
from services.system.msc_master_capabilities import REGISTRY

SCHEMA="MSC-PLAN-ROLLBACK-1.0"
FIELD="plan_rollback"
CAP=re.compile(r"[a-z][a-z0-9.-]{0,79}\Z")
MAX_VALUE=10**12

def model_value(value):
    return type(value) is int and -MAX_VALUE<=value<=MAX_VALUE

def operation(value):
    return type(value) is dict and set(value)=={"expected","replacement"} and all(model_value(v) for v in value.values())

def parse(observations,graph):
    if FIELD not in observations:
        return {}
    raw=observations[FIELD]
    if not graph["declared"] or type(raw) is not dict or set(raw)!={"schema","steps"} or raw["schema"]!=SCHEMA:
        raise ValueError("invalid_plan_rollback")
    rows=raw["steps"]
    if type(rows) is not list or not 1<=len(rows)<=32:
        raise ValueError("invalid_plan_rollback_count")
    valid={r["id"] for r in graph["steps"]}
    result={}
    for row in rows:
        if type(row) is not dict or set(row)!={"step_id","compensation_capability_id","compensation_revision","fixture"}:
            raise ValueError("invalid_plan_rollback_step")
        key,cap,rev,fixture=(row[k] for k in ("step_id","compensation_capability_id","compensation_revision","fixture"))
        if (type(key) is not str or key not in valid or key in result
            or type(cap) is not str or not CAP.fullmatch(cap) or type(rev) is not int or not 1<=rev<=1000
            or type(fixture) is not dict or set(fixture)!={"initial","forward","compensation"}
            or not model_value(fixture["initial"]) or not operation(fixture["forward"]) or not operation(fixture["compensation"])):
            raise ValueError("invalid_plan_rollback_step")
        result[key]=row
    return result

def cas(value,op):
    if value!=op["expected"]:
        return value,False
    return op["replacement"],True

def verify_model(fixture):
    """An isolated integer model; it never invokes a native capability."""
    initial=fixture["initial"]
    forward=fixture["forward"]
    compensation=fixture["compensation"]
    changed,applied=cas(initial,forward)
    restored,compensated=cas(changed,compensation)
    stale=changed+1
    preserved,stale_applied=cas(stale,compensation)
    forward_stale=initial+1
    forward_preserved,forward_stale_applied=cas(forward_stale,forward)
    checks={"forward_applied":applied and changed!=initial,
            "compensation_restored_initial":applied and compensated and restored==initial,
            "stale_compensation_rejected":not stale_applied and preserved==stale,
            "stale_forward_rejected":not forward_stale_applied and forward_preserved==forward_stale}
    return {"fixture_sha256":digest(fixture),"checks":checks,"isolated_model_passed":all(checks.values()),
            "native_compensation_tested":False,"native_dispatch_performed":False}

def assess_step(risk,report,registry=REGISTRY):
    effect=risk["catalog_effect"]
    reversibility=risk["reported_reversibility"]
    reasons=set()
    model=None
    catalog_matched=False
    if reversibility=="irreversible":
        status="reported_irreversible"
        reasons.add("irreversible_effect_requires_explicit_review")
        if report:
            reasons.add("compensation_claim_conflicts_with_irreversibility")
    elif effect=="declared_read" and reversibility=="not_applicable" and report is None:
        status="not_applicable_to_declared_read"
        reasons.add("actual_read_side_effects_unverified")
    elif report is None:
        status="compensation_missing"
        reasons.add("compensation_contract_missing")
    else:
        cap=registry.by_id.get(report["compensation_capability_id"])
        catalog_matched=(cap is not None and cap.lifecycle=="active" and cap.revision==report["compensation_revision"] and cap.method!="GET")
        model=verify_model(report["fixture"])
        if not catalog_matched:
            reasons.add("compensation_catalog_binding_unverified")
        if not model["isolated_model_passed"]:
            reasons.add("isolated_compensation_model_failed")
        if reversibility!="reversible_claimed":
            reasons.add("reversibility_not_explicitly_claimed")
        if effect!="potential_mutation":
            reasons.add("forward_mutation_effect_unverified")
        if risk["reported_scope"]!="same_project":
            reasons.add("compensation_scope_unverified")
        status="isolated_model_only" if not reasons else "compensation_held"
        reasons.add("native_compensation_execution_unverified")
    reasons.update(("actual_target_snapshot_unverified","native_compensation_grant_unverified"))
    return {"step_id":risk["step_id"],"required":risk["required"],"status":status,
            "reported_reversibility":reversibility,
            "compensation_capability_id":report["compensation_capability_id"] if report else None,
            "compensation_revision":report["compensation_revision"] if report else None,
            "compensation_catalog_matched":catalog_matched,"model_verification":model,
            "blockers":sorted(reasons),"native_rollback_verified":False,
            "reversible_verified":False,"review_hold":True,"dispatch_allowed":False}

def assess(goal,observations,constraints,scoped,facts):
    graph=validate(goal,observations,constraints,scoped)
    reports=parse(observations,graph)
    risk=assess_risk(goal,observations,constraints,scoped,facts)
    steps=[assess_step(r,reports.get(r["step_id"])) for r in risk["steps"]]
    by_id={r["step_id"]:r for r in steps}
    variants=[]
    for kind,ids in (("mandatory_closure",graph["required_closure"]),("all_declared_steps",graph["order"])):
        if not ids:
            continue
        variants.append({"kind":kind,"step_ids":list(ids),
            "reverse_dependency_review_order":[key for key in reversed(ids) if by_id[key]["status"]!="not_applicable_to_declared_read"],
            "reported_irreversible_steps":[key for key in ids if by_id[key]["status"]=="reported_irreversible"],
            "native_rollback_verified":False,"review_hold":True})
    result={"schema":SCHEMA,"declared":graph["declared"],"graph_sha256":graph.get("graph_sha256"),
        "risk_sha256":risk["risk_sha256"],"scope_admitted":scoped is True,"steps":steps,"variants":variants,
        "review_hold":bool(steps),"native_rollback_verified":False,"native_snapshot_verified":False,
        "compensation_dispatched":False,"execution_allowed":False,"grants_authority":False}
    return {**result,"rollback_sha256":digest(result)}

def verify_cycle_rollback(cycle):
    ev=cycle["evidence"]
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if canonical(expected)!=canonical(ev["plan_rollback"]):
        raise ValueError("plan_rollback_receipt_mismatch")
    return expected
