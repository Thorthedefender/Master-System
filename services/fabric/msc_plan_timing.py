"""PR37-110: urgency is deadline evidence, not importance or permission."""
from datetime import datetime,timezone,timedelta
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_plan_feasibility import assess
from services.fabric.msc_constraint_verification import projection,check

SCHEMA="MSC-PLAN-TIMING-1.0"
FIELD="plan_timing"
# Strict offset-aware timestamp, no free text emergency or priority override.
STAMP=re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})\Z")
URGENCY={"overdue":0,"due_within_hour":1,"due_within_day":2,"later":3,"unspecified":4}

def instant(value):
    if type(value) is not str or not STAMP.fullmatch(value):
        raise ValueError("invalid_plan_deadline")
    try:
        return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(timezone.utc)
    except (ValueError,OverflowError):
        raise ValueError("invalid_plan_deadline") from None

def deadlines(observations,graph):
    if FIELD not in observations:
        return {}
    raw=observations[FIELD]
    if not graph["declared"] or type(raw) is not dict or set(raw)!={"schema","deadlines"} or raw["schema"]!=SCHEMA:
        raise ValueError("invalid_plan_timing")
    rows=raw["deadlines"]
    if type(rows) is not list or not 1<=len(rows)<=32:
        raise ValueError("invalid_plan_deadline_count")
    valid={s["id"] for s in graph["steps"]}
    result={}
    for row in rows:
        if type(row) is not dict or set(row)!={"step_id","deadline"}:
            raise ValueError("invalid_plan_deadline_entry")
        key=row["step_id"]
        if type(key) is not str or key not in valid or key in result:
            raise ValueError("invalid_plan_deadline_entry")
        result[key]=instant(row["deadline"])
    return result

def band(deadline,as_of):
    if deadline is None:
        return "unspecified"
    delta=deadline-as_of
    if delta<=timedelta(0):
        return "overdue"
    if delta<=timedelta(hours=1):
        return "due_within_hour"
    if delta<=timedelta(days=1):
        return "due_within_day"
    return "later"

def preview(goal,observations,constraints,scoped,facts,as_of):
    graph=validate(goal,observations,constraints,scoped)
    declared=FIELD in observations
    times=deadlines(observations,graph)
    reference=instant(as_of)
    result={"schema":SCHEMA,"declared":declared,"as_of":reference.isoformat() if declared else None,
        "request_sha256":graph["request_sha256"],"graph_sha256":graph.get("graph_sha256"),
        "rows":[],"review_order":[],"review_hold":False,"deadline_feasibility_verified":False,
        "deadline_truth_verified":False,"urgency_overrides_safety":False,"execution_allowed":False,"grants_authority":False}
    if not declared:
        return {**result,"timing_sha256":digest(result)}
    gates=assess(goal,observations,constraints,scoped,facts)
    hold={r["step_id"]:r["review_hold"] for r in gates["steps"]}
    constraint_hold=check(constraints,facts)["review_hold"]
    required=set(graph["required_closure"])
    steps={r["id"]:r for r in graph["steps"]}
    # Deadline propagates to prerequisite review, but cannot upgrade a grant.
    effective=dict(times)
    for key in reversed(graph["order"]):
        if key in effective:
            for dep in steps[key]["depends_on"]:
                effective[dep]=min(effective.get(dep,effective[key]),effective[key])
    rows={}
    for key in graph["order"]:
        due=effective.get(key)
        urgency=band(due,reference)
        rows[key]={"step_id":key,"importance":"mandatory" if key in required else "optional",
                   "reported_deadline":times[key].isoformat() if key in times else None,
                   "effective_review_deadline":due.isoformat() if due else None,"urgency":urgency,
                   "deadline_inherited":due is not None and due!=times.get(key),
                   "review_hold":bool(hold[key] or constraint_hold),"dispatch_allowed":False}
    # Stable dependency-respecting review order, required before optional
    # among ready nodes. Only review attention is prioritized, never execution.
    remaining=set(rows)
    completed=set()
    while remaining:
        ready=[key for key in remaining if set(steps[key]["depends_on"])<=completed]
        key=min(ready,key=lambda k:(k not in required,URGENCY[rows[k]["urgency"]],
                 rows[k]["effective_review_deadline"] or "",k))
        result["review_order"].append(key)
        completed.add(key)
        remaining.remove(key)
    result["rows"]=[rows[k] for k in sorted(rows)]
    result["review_hold"]=any(rows[k]["review_hold"] or rows[k]["urgency"]=="overdue" for k in required)
    return {**result,"timing_sha256":digest(result)}

def verify_cycle_timing(cycle):
    ev=cycle["evidence"]
    receipt=ev["plan_timing"]
    expected=preview(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]),
        receipt["as_of"] if receipt["declared"] else "2000-01-01T00:00:00+00:00")
    if canonical(expected)!=canonical(receipt):
        raise ValueError("plan_timing_receipt_mismatch")
    return expected
