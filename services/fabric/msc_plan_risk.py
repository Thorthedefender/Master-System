"""PR37-119: conservative effect, scope and reversibility risk classification."""
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_plan_impact import preview
from services.fabric.msc_constraint_verification import projection

SCHEMA="MSC-PLAN-RISK-1.0"
FIELD="plan_risk"
TIERS={"low":0,"moderate":1,"high":2,"critical":3,"unknown":4}
SCOPES=("same_project","cross_project","external","unknown")
REVERSIBILITY=("irreversible","reversible_claimed","unknown","not_applicable")

def parse(observations,graph):
    if FIELD not in observations:
        return {}
    raw=observations[FIELD]
    if not graph["declared"] or type(raw) is not dict or set(raw)!={"schema","steps"} or raw["schema"]!=SCHEMA:
        raise ValueError("invalid_plan_risk")
    rows=raw["steps"]
    if type(rows) is not list or not 1<=len(rows)<=32:
        raise ValueError("invalid_plan_risk_count")
    valid={r["id"] for r in graph["steps"]}
    result={}
    for row in rows:
        if type(row) is not dict or set(row)!={"step_id","scope","reversibility"}:
            raise ValueError("invalid_plan_risk_step")
        key=row["step_id"]
        if type(key) is not str or key not in valid or key in result or row["scope"] not in SCOPES or row["reversibility"] not in REVERSIBILITY:
            raise ValueError("invalid_plan_risk_step")
        result[key]=row
    return result

def classify(step,report):
    effect=step["declared_effect"]
    scope=report["scope"] if report else "unknown"
    reversible=report["reversibility"] if report else "unknown"
    estimate=step.get("reported_estimate") or {}
    reported=estimate.get("maximum_reported_risk")
    reasons={"actual_effect_unverified","actual_target_scope_unverified"}
    floors=[]
    unknown=[]
    if effect=="potential_mutation":
        floors.append("high")
        reasons.add("potential_native_mutation")
        if reversible=="not_applicable":
            unknown.append("mutation_reversibility_invalid")
    elif effect=="declared_read":
        floors.append("moderate") # GET is not proof of no side effects or disclosure.
    else:
        unknown.append("operation_effect_unknown")
    if scope in ("cross_project","external"):
        floors.append("critical")
        reasons.add("cross_project_or_external_scope_reported")
    elif scope=="unknown":
        unknown.append("affected_scope_unknown")
    if reversible=="irreversible":
        floors.append("critical")
        reasons.add("irreversible_effect_reported")
    elif reversible=="unknown" and effect!="declared_read":
        unknown.append("reversibility_unknown")
    elif reversible=="reversible_claimed":
        reasons.add("compensation_not_verified")
    if reported in ("low","moderate","high","critical"):
        floors.append(reported)
    else:
        unknown.append("reported_risk_unavailable")
    floor=max(floors,key=TIERS.__getitem__) if floors else None
    return {"step_id":step["step_id"],"required":step["required"],"catalog_effect":effect,
            "reported_scope":scope,"reported_reversibility":reversible,"reported_risk":reported,
            "minimum_known_tier":floor,"tier":"unknown" if unknown else floor,
            "unknown_reasons":sorted(unknown),"reasons":sorted(reasons),
            "actual_risk_verified":False,"review_hold":True,"dispatch_allowed":False}

def assess(goal,observations,constraints,scoped,facts):
    graph=validate(goal,observations,constraints,scoped)
    reports=parse(observations,graph)
    impact=preview(goal,observations,constraints,scoped,facts)
    rows=[classify(step,reports.get(step["step_id"])) for step in impact["steps"]]
    variants=[]
    for kind,ids in (("mandatory_closure",graph["required_closure"]),("all_declared_steps",graph["order"])):
        selected=[r for r in rows if r["step_id"] in ids]
        if not selected:
            continue
        floors=[r["minimum_known_tier"] for r in selected if r["minimum_known_tier"] is not None]
        variants.append({"kind":kind,"step_ids":list(ids),"tier":max((r["tier"] for r in selected),key=TIERS.__getitem__),
            "minimum_known_tier":max(floors,key=TIERS.__getitem__) if floors else None,
            "unknown_steps":[r["step_id"] for r in selected if r["tier"]=="unknown"],"review_hold":True})
    result={"schema":SCHEMA,"declared":graph["declared"],"graph_sha256":graph.get("graph_sha256"),
        "scope_admitted":scoped is True,"impact_sha256":digest(impact),"steps":rows,"variants":variants,
        "review_hold":bool(rows),"risk_truth_verified":False,"project_isolation_verified":False,
        "execution_allowed":False,"grants_authority":False}
    return {**result,"risk_sha256":digest(result)}

def verify_cycle_risk(cycle):
    ev=cycle["evidence"]
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if canonical(expected)!=canonical(ev["plan_risk"]):
        raise ValueError("plan_risk_receipt_mismatch")
    return expected
