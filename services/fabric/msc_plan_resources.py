"""PR37-111: cumulative declared resource envelopes, never a reservation."""
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_constraint_verification import projection

SCHEMA="MSC-PLAN-RESOURCES-1.0"
FIELD="plan_resources"
DIMENSIONS=("cpu_ms","disk_bytes","elapsed_ms","effect_count")
MAX_QUANTITY=10**15

def vector(value):
    if type(value) is not dict or set(value)!=set(DIMENSIONS):
        raise ValueError("invalid_plan_resource_vector")
    if any(type(value[k]) is not int or not 0<=value[k]<=MAX_QUANTITY for k in DIMENSIONS):
        raise ValueError("invalid_plan_resource_quantity")
    return {k:value[k] for k in DIMENSIONS}

def parse(observations,graph):
    if FIELD not in observations:
        return None
    raw=observations[FIELD]
    if not graph["declared"] or type(raw) is not dict or set(raw)!={"schema","limits","steps"} or raw["schema"]!=SCHEMA:
        raise ValueError("invalid_plan_resources")
    limits=vector(raw["limits"])
    rows=raw["steps"]
    if type(rows) is not list or len(rows)>32:
        raise ValueError("invalid_plan_resource_steps")
    valid={r["id"] for r in graph["steps"]}
    demands={}
    for row in rows:
        if type(row) is not dict or set(row)!={"step_id","demand"}:
            raise ValueError("invalid_plan_resource_step")
        key=row["step_id"]
        if type(key) is not str or key not in valid or key in demands:
            raise ValueError("invalid_plan_resource_step")
        demands[key]=vector(row["demand"])
    return limits,demands

def aggregate(ids,limits,demands):
    missing=sorted(set(ids)-set(demands))
    known={k:sum(demands[s][k] for s in ids if s in demands) for k in DIMENSIONS}
    exceeded=[k for k in DIMENSIONS if known[k]>limits[k]]
    remaining={k:limits[k]-known[k] for k in DIMENSIONS}
    return {"step_ids":list(ids),"known_demand_lower_bound":known,
        "total_reported_demand":None if missing else known,
        "reported_remaining_upper_bound":remaining,"missing_steps":missing,
        "exceeded_dimensions":exceeded,"fits_reported_envelope":not missing and not exceeded,
        "review_hold":bool(missing or exceeded),"reservation_created":False}

def assess(goal,observations,constraints,scoped,facts):
    graph=validate(goal,observations,constraints,scoped)
    parsed=parse(observations,graph)
    result={"schema":SCHEMA,"declared":parsed is not None,"request_sha256":graph["request_sha256"],
        "graph_sha256":graph.get("graph_sha256"),"reported_limits":None,"variants":[],
        "review_hold":False,"live_capacity_verified":False,"estimate_accuracy_measured":False,
        "reservation_created":False,"execution_allowed":False,"grants_authority":False}
    if parsed is not None:
        limits,demands=parsed
        result["reported_limits"]=limits
        for kind,ids in (("mandatory_closure",graph["required_closure"]),("all_declared_steps",graph["order"])):
            row=aggregate(ids,limits,demands)
            result["variants"].append({"kind":kind,**row})
        # Even when declared estimates fit, actual host capacity is unknown.
        result["review_hold"]=True
        result["blockers"]=["live_capacity_unverified","resource_reservation_unavailable"]
        if result["variants"][0]["review_hold"]:
            result["blockers"].append("mandatory_resource_envelope_held")
    return {**result,"resource_sha256":digest(result)}

def verify_cycle_resources(cycle):
    ev=cycle["evidence"]
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if canonical(expected)!=canonical(ev["plan_resources"]):
        raise ValueError("plan_resource_receipt_mismatch")
    return expected
