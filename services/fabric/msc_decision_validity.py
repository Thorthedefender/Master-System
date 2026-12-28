"""PR37-123: immutable proposal validity window, separate from grant validity."""
from datetime import timedelta
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_timing import instant, deadlines
from services.fabric.msc_plan_graph import validate

SCHEMA="MSC-DECISION-VALIDITY-1.0"
FIELD="decision_validity"
MAX_SECONDS=900

def parse(observations,graph):
    if FIELD not in observations:
        return MAX_SECONDS
    raw=observations[FIELD]
    if (not graph["declared"] or type(raw) is not dict or set(raw)!={"schema","maximum_age_seconds"}
        or raw["schema"]!=SCHEMA or type(raw["maximum_age_seconds"]) is not int
        or not 1<=raw["maximum_age_seconds"]<=MAX_SECONDS):
        raise ValueError("invalid_decision_validity")
    return raw["maximum_age_seconds"]

def assess(goal,observations,constraints,scoped,as_of,dependencies):
    graph=validate(goal,observations,constraints,scoped)
    age=parse(observations,graph)
    start=instant(as_of)
    expires=start+timedelta(seconds=age)
    required=set(graph["required_closure"])
    times=deadlines(observations,graph)
    caps=[times[k] for k in required if k in times]
    if caps:
        expires=min(expires,*caps)
    receipt={"schema":SCHEMA,"declared":graph["declared"],"graph_sha256":graph.get("graph_sha256"),
        "scope_admitted":scoped is True,"observed_at":start.isoformat(),
        "expires_at":expires.isoformat(),"maximum_age_seconds":age,
        "source_dependencies_sha256":digest(dependencies),
        "expired_at_creation":expires<=start,"review_hold":graph["declared"] and expires<=start,
        "historical_replay_is_current":False,"source_freshness_verified":False,
        "execution_allowed":False,"grants_authority":False}
    return {**receipt,"validity_sha256":digest(receipt)}

def verify_cycle_validity(cycle):
    ev=cycle["evidence"]
    actual=ev["decision_validity"]
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],actual["observed_at"],ev["source_dependencies"])
    if canonical(actual)!=canonical(expected):
        raise ValueError("decision_validity_receipt_mismatch")
    return expected

def current(receipt,now):
    if (type(receipt) is not dict or receipt.get("schema")!=SCHEMA
        or receipt.get("validity_sha256")!=digest({k:v for k,v in receipt.items() if k!="validity_sha256"})):
        raise ValueError("decision_validity_receipt_mismatch")
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("decision_validity_clock_missing")
    start,end=instant(receipt["observed_at"]),instant(receipt["expires_at"])
    status="not_yet_valid" if now<start else "expired" if now>=end else "within_window"
    if not receipt["declared"]:
        status="explicit_plan_missing"
    return {"schema":SCHEMA,"status":status,"within_window":status=="within_window",
            "source_revalidation_required":True,"execution_allowed":False,"grants_authority":False}

def require_current(cycle,now):
    if "decision_validity" not in cycle.get("evidence",{}):
        raise PermissionError("decision_validity_missing")
    result=current(verify_cycle_validity(cycle),now)
    if not result["within_window"]:
        raise PermissionError("decision_validity_"+result["status"])
    return result
