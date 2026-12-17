"""PR37-117: bounded, request-scoped soft preference precedence.

Only explicit structured reports are compared. The legacy scope token does
not authenticate an owner, and historical reports are not a learned store.
"""
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_graph import validate

SCHEMA="MSC-PLAN-PREFERENCES-1.0"
FIELD="plan_preferences"
MAX_WEIGHT=100

def parse(observations,graph):
    if FIELD not in observations:
        return None
    raw=observations[FIELD]
    if (not graph["declared"] or type(raw) is not dict or set(raw)!={"schema","current","historical"}
        or raw["schema"]!=SCHEMA):
        raise ValueError("invalid_plan_preferences")
    valid={r["id"] for r in graph["steps"]}
    def lane(rows):
        if type(rows) is not list or len(rows)>32:
            raise ValueError("invalid_plan_preference_count")
        result={}
        for row in rows:
            if type(row) is not dict or set(row)!={"step_id","prefer","weight","revision"}:
                raise ValueError("invalid_plan_preference")
            key=row["step_id"]
            if (type(key) is not str or key not in valid or key in result
                or type(row["prefer"]) is not bool or type(row["weight"]) is not int
                or not 1<=row["weight"]<=MAX_WEIGHT or type(row["revision"]) is not int
                or not 1<=row["revision"]<2**63):
                raise ValueError("invalid_plan_preference")
            result[key]=dict(row)
        return result
    return lane(raw["current"]),lane(raw["historical"])

def assess(goal,observations,constraints,scoped):
    graph=validate(goal,observations,constraints,scoped)
    parsed=parse(observations,graph)
    receipt={"schema":SCHEMA,"declared":parsed is not None,
        "graph_sha256":graph.get("graph_sha256"),"constraints_sha256":digest(constraints),
        "scope_admitted":scoped is True,"effective":[],"overrides":[],"held":[],
        "review_hold":False,"owner_identity_verified":False,"historical_store_authenticated":False,
        "hard_constraints_changed":False,"durable_preferences_mutated":False,
        "execution_allowed":False,"grants_authority":False}
    if parsed is not None:
        current,history=parsed
        mandatory=set(graph["required_closure"])
        for key in sorted(set(current)|set(history)):
            now,old=current.get(key),history.get(key)
            selected=now if now is not None else old
            if now is not None and old is not None:
                receipt["overrides"].append({"step_id":key,"current_sha256":digest(now),
                    "historical_sha256":digest(old),"current_revision":now["revision"],
                    "historical_revision":old["revision"],"changed":(now["prefer"],now["weight"])!=(old["prefer"],old["weight"]),
                    "reason":"current_explicit_report_precedence"})
            # No historical fallback into the optimizer without provenance.
            if scoped is not True or now is None or (key in mandatory and not selected["prefer"]):
                receipt["held"].append({"step_id":key,"reason":"scope_not_admitted" if scoped is not True
                    else "historical_preference_unverified" if now is None else "mandatory_step_cannot_be_excluded"})
                continue
            receipt["effective"].append({**selected,"source":"current_explicit_report","review_only":True})
        receipt["review_hold"]=bool(receipt["held"])
    return {**receipt,"preference_sha256":digest(receipt)}

def verify_cycle_preferences(cycle):
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
                    cycle["context_manifest"]["scope_admission_checked"])
    if canonical(expected)!=canonical(cycle["evidence"]["plan_preferences"]):
        raise ValueError("plan_preference_receipt_mismatch")
    return expected
