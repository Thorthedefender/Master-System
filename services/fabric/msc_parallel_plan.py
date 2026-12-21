"""PR37-131: bounded conflict-aware review waves, not a native executor."""
import re
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_plan_branches import assess_graph
from services.fabric.msc_plan_resources import parse as resource_contract,aggregate
from services.fabric.msc_constraint_verification import projection

SCHEMA="MSC-PARALLEL-PLAN-1.0"
FIELD="plan_access"
KEY=re.compile(r"[a-z][a-z0-9_.:-]{0,119}\Z")

def parse(observations,graph):
    if FIELD not in observations:
        return None
    raw=observations[FIELD]
    if (not graph["declared"] or type(raw) is not dict or set(raw)!={"schema","max_parallel","steps"}
        or raw["schema"]!=SCHEMA or type(raw["max_parallel"]) is not int or not 1<=raw["max_parallel"]<=8
        or type(raw["steps"]) is not list or not 1<=len(raw["steps"])<=32):
        raise ValueError("invalid_plan_access")
    valid={s["id"] for s in graph["steps"]}
    result={}
    for row in raw["steps"]:
        if type(row) is not dict or set(row)!={"step_id","reads","writes"}:
            raise ValueError("invalid_plan_access_step")
        key=row["step_id"]
        if type(key) is not str or key not in valid or key in result:
            raise ValueError("invalid_plan_access_step")
        for mode in ("reads","writes"):
            keys=row[mode]
            if (type(keys) is not list or len(keys)>32 or any(type(k) is not str or not KEY.fullmatch(k) for k in keys)
                or len(set(keys))!=len(keys)):
                raise ValueError("invalid_plan_access_key")
        if not row["reads"] and not row["writes"]:
            raise ValueError("empty_plan_access_claim")
        result[key]={mode:set(row[mode]) for mode in ("reads","writes")}
    return raw["max_parallel"],result

def conflicts(left,right):
    return (left["writes"] & (right["reads"]|right["writes"])) | (right["writes"] & left["reads"])

def waves(graph,access,branches,resources,scoped):
    steps={r["id"]:r for r in graph["steps"]}
    selected=set(graph["order"])
    uncertain=set(branches["held_steps"])
    excluded=set(branches["excluded_steps"])
    if not (uncertain|excluded)<=selected:
        raise ValueError("parallel_branch_binding_invalid")
    # A simultaneous exclusion and uncertainty is still an unresolved hold.
    excluded-=uncertain
    pending=selected-excluded
    held=set(uncertain)
    done=set()
    result=[]
    collisions=[]
    max_parallel,claims=access if access else (1,{})
    required=set(graph["required_closure"])
    while pending:
        for key in graph["order"]:
            if key in pending and (set(steps[key]["depends_on"]) & (held|excluded)):
                held.add(key)
        ready=[k for k in graph["order"] if k in pending-held and set(steps[k]["depends_on"])<=done]
        ready.sort(key=lambda k:(k not in required,k))
        if not ready:
            held.update(pending)
            break
        batch=[]
        for key in ready:
            if scoped is not True or key not in claims or resources is None:
                held.add(key)
                continue
            # Unknown, empty or excessive resource estimates cannot occupy a wave.
            if aggregate([key],*resources)["review_hold"]:
                held.add(key)
                continue
            if len(batch)>=max_parallel:
                continue
            overlaps=[(other,conflicts(claims[key],claims[other])) for other in batch]
            overlaps=[(other,keys) for other,keys in overlaps if keys]
            if overlaps:
                collisions.extend({"first":other,"second":key,"key_digests":sorted(digest(k) for k in keys)}
                                  for other,keys in overlaps)
                continue
            if aggregate([*batch,key],*resources)["review_hold"]:
                continue
            batch.append(key)
        if not batch:
            if not set(ready)<=held:
                raise ValueError("parallel_review_no_progress")
            continue
        result.append({"step_ids":batch,"reported_envelope":aggregate(batch,*resources),
                       "native_concurrency_verified":False,"dispatch_allowed":False})
        pending.difference_update(batch)
        done.update(batch)
    return result,sorted(held),collisions

def assess(goal,observations,constraints,scoped,facts):
    graph=validate(goal,observations,constraints,scoped)
    access=parse(observations,graph)
    branches=assess_graph(graph,observations,facts,scoped)
    resources=resource_contract(observations,graph)
    groups,held,collisions=waves(graph,access,branches,resources,scoped) if graph["declared"] else ([],[],[])
    result={"schema":SCHEMA,"declared":graph["declared"],"access_declared":access is not None,
        "graph_sha256":graph.get("graph_sha256"),"access_sha256":digest(observations.get(FIELD)),
        "branch_sha256":branches["branch_sha256"],"review_waves":groups,"held_steps":held,
        "serialized_conflicts":collisions,"review_hold":graph["declared"],
        "native_access_verified":False,"reservation_verified":False,"parallel_dispatch_allowed":False,
        "execution_allowed":False,"grants_authority":False}
    return {**result,"parallel_sha256":digest(result)}

def verify_cycle_parallel(cycle):
    ev=cycle["evidence"]
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if canonical(expected)!=canonical(ev["parallel_plan"]):
        raise ValueError("parallel_plan_receipt_mismatch")
    return expected
