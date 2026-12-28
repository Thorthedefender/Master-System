"""PR37-111: cumulative declared resource envelopes, never a reservation."""
from services.fabric.msc_context_budget import canonical
from fractions import Fraction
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
    if type(ids) not in (list,tuple) or len(ids)>32 or any(type(k) is not str or not 1<=len(k)<=160 for k in ids) or len(ids)!=len(set(ids)):
        raise ValueError("invalid_plan_resource_step_inventory")
    vector(limits)
    if type(demands) is not dict or len(demands)>32:
        raise ValueError("invalid_plan_resource_demand_inventory")
    for k,v in demands.items():
        if type(k) is not str or not 1<=len(k)<=160:
            raise ValueError("invalid_plan_resource_demand_inventory")
        vector(v)
    missing=sorted(set(ids)-set(demands))
    known={k:sum(demands[s][k] for s in ids if s in demands) for k in DIMENSIONS}
    exceeded=[k for k in DIMENSIONS if known[k]>limits[k]]
    remaining={k:limits[k]-known[k] for k in DIMENSIONS}
    return {"step_ids":list(ids),"known_demand_lower_bound":known,
        "total_reported_demand":None if missing else known,
        "reported_remaining_upper_bound":remaining,"missing_steps":missing,
        "exceeded_dimensions":exceeded,"fits_reported_envelope":bool(ids) and not missing and not exceeded,
        "review_hold":not ids or bool(missing or exceeded),"reservation_created":False}


def pressure(ids,limits,demands):
    """Exact review-only bottleneck estimate. An empty/over-limit plan is held."""
    row=aggregate(ids,limits,demands)
    utilization={}
    for dimension in DIMENSIONS:
        cap=limits[dimension];value=row["known_demand_lower_bound"][dimension]
        utilization[dimension]=None if cap==0 and value>0 else str(Fraction(value,cap)) if cap else "0"
    available=all(x is not None for x in utilization.values())
    peak=max((Fraction(v) for v in utilization.values() if v is not None),default=Fraction(0))
    material={"schema":"MSC-PLAN-RESOURCE-PRESSURE-1.0","step_ids":list(ids),
        "resource_limit_sha256":digest(limits),"resource_claims_sha256":digest(demands),
        "utilization_exact":utilization,"peak_utilization_exact":str(peak) if available else None,
        "bottleneck_dimensions":[k for k in DIMENSIONS if utilization[k] is None or (available and Fraction(utilization[k])==peak)],
        "reported_capacity_held":not ids or row["review_hold"],"missing_step_demands":row["missing_steps"],
        "live_capacity_verified":False,"measurement_calibrated":False,
        "physical_reservation_created":False,"execution_allowed":False,"grants_authority":False}
    return {**material,"pressure_sha256":digest(material)}

def estimate_error(reported,observed,*,provenance="caller_report"):
    """Compare two numeric vectors; never authenticate the observed vector."""
    if provenance!="caller_report":
        raise ValueError("resource_measurement_provenance_invalid")
    old=vector(reported);new=vector(observed)
    delta={k:new[k]-old[k] for k in DIMENSIONS}
    over=[k for k in DIMENSIONS if new[k]>old[k]]
    material={"schema":"MSC-RESOURCE-ESTIMATE-ERROR-1.0",
        "reported_sha256":digest(old),"observed_report_sha256":digest(new),
        "signed_error":delta,"underestimated_dimensions":over,
        "absolute_error":{k:abs(delta[k]) for k in DIMENSIONS},
        "measurement_authenticated":False,"host_telemetry_verified":False,
        "reestimate_required":bool(over),"policy_auto_adjusted":False,
        "execution_allowed":False,"grants_authority":False}
    return {**material,"error_sha256":digest(material)}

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
            result["variants"].append({"kind":kind,**row,
                "pressure":pressure(ids,limits,demands)})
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
