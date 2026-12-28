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

def waves(graph,access,branches,resources,scoped,*,wave_admitted=None):
    steps={r["id"]:r for r in graph["steps"]}
    order=graph["order"]
    if (type(order) is not list or len(order)>32 or len(order)!=len(set(order))
        or len(steps)!=len(graph["steps"]) or set(order)!=set(steps)):
        raise ValueError("parallel_graph_inventory_invalid")
    seen=set()
    for key in order:
        deps=steps[key]["depends_on"]
        if type(deps) is not list or len(deps)!=len(set(deps)) or not set(deps)<=seen:
            raise ValueError("parallel_dependency_order_invalid")
        seen.add(key)
    selected=set(order)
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
            if aggregate([key],*resources)["review_hold"] or (wave_admitted is not None and not wave_admitted([key])):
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
            if aggregate([*batch,key],*resources)["review_hold"] or (wave_admitted is not None and not wave_admitted([*batch,key])):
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

def native_review_waves(cycle,review,impact,*,isolation=None,feasibility=None):
    """Use actual authorized native table footprints, conservatively treating
    every mutation as conflicting with all reads/writes in the same table.
    No lock or worker dispatch is acquired.
    """
    from services.fabric.msc_plan_revision import verify_cycle_plan_revision
    rev=verify_cycle_plan_revision(cycle)
    if (impact.get("live_impact_sha256")!=digest({k:v for k,v in impact.items() if k!="live_impact_sha256"})
        or impact.get("cycle_id")!=cycle["cycle_id"] or impact.get("revision_sha256")!=rev["revision_sha256"]
        or impact.get("review_receipt_sha256")!=review["receipt_sha256"] or impact.get("execution_allowed") is not False or impact.get("grants_authority",False) is not False):
        raise ValueError("native_parallel_impact_binding")
    graph=cycle["evidence"]["plan_graph"]
    if not graph["declared"]:
        return None
    declared=parse(cycle["observations"],graph)
    claims={}
    rows=impact["steps"]
    if len(rows)!=len(graph["order"]) or {r["step_id"] for r in rows}!=set(graph["order"]):
        raise ValueError("native_parallel_impact_inventory")
    for row in rows:
        if row["native_footprint_available"] is not True or row["blockers"]:
            continue
        footprint=row["native_footprint"]
        if type(footprint) is not dict or footprint.get("effect") not in ("read_only","potential_mutation") or footprint.get("actual_effect_verified",False) is not False:
            raise ValueError("native_parallel_footprint_invalid")
        field="tables" if footprint["effect"]=="read_only" else "expected_world_writes"
        tables=footprint.get(field)
        if type(tables) is not list or len(tables)>16 or any(type(t) is not dict or type(t.get("table")) is not str or not 1<=len(t["table"])<=160 for t in tables) or len({t["table"] for t in tables})!=len(tables):
            raise ValueError("native_parallel_footprint_inventory")
        if footprint["effect"]=="read_only" and footprint["selected_identity_inventory_exact"] is True:
            claims[row["step_id"]]={"reads":{r["table"] for r in footprint["tables"]}|{"world_temporal_observations","in_memory_freshness"},"writes":set()}
        elif footprint["effect"]=="potential_mutation":
            claims[row["step_id"]]={"reads":{"world_entities","world_temporal_observations"},
                "writes":{r["table"] for r in footprint["expected_world_writes"]}|{"in_memory_freshness"}|set(footprint["expected_external_effects"])}
    # Retain declared conflicts as additional conservative constraints; never
    # replace an owner-declared shared dependency with a narrower footprint.
    if declared:
        for key in list(claims):
            if key not in declared[1]:
                del claims[key]
                continue
            for mode in ("reads","writes"):
                claims[key][mode].update("declared:"+v for v in declared[1][key][mode])
    branches=cycle["evidence"]["plan_branches"]
    if isolation is not None:
        if (isolation.get("native_isolation_sha256")!=digest({k:v for k,v in isolation.items() if k!="native_isolation_sha256"})
            or isolation.get("cycle_id")!=cycle["cycle_id"] or isolation.get("revision_sha256")!=rev["revision_sha256"]
            or isolation.get("impact_sha256")!=impact["live_impact_sha256"] or isolation.get("review_receipt_sha256")!=review["receipt_sha256"]
            or isolation.get("execution_allowed") is not False
            or isolation.get("grants_authority") is not False):
            raise ValueError("native_parallel_isolation_binding")
        classified=isolation["isolation"]
        if (classified.get("isolation_sha256")!=digest({k:v for k,v in classified.items() if k!="isolation_sha256"})
            or classified.get("graph_sha256")!=graph.get("graph_sha256") or classified.get("isolated_model") is not False
            or classified.get("native_completion_verified") is not False or classified.get("execution_allowed") is not False
            or classified.get("grants_authority") is not False):
            raise ValueError("native_parallel_classification_binding")
        rows=classified["steps"]
        if len(rows)!=len(graph["order"]) or {r["step_id"] for r in rows}!=set(graph["order"]):
            raise ValueError("native_parallel_isolation_inventory")
        # A current checkpoint uncertainty or failed native feasibility probe
        # must not appear in a later review wave, even if its impact probe passed.
        held_now={r["step_id"] for r in rows if r["state"] in ("failed","uncertain","dependency_held")}
        branches={**branches,"held_steps":sorted(set(branches["held_steps"])|held_now)}
    resources=resource_contract(cycle["observations"],graph)
    wave_admitted=None
    sampled=None
    if feasibility is not None:
        if (feasibility.get("live_feasibility_sha256")!=digest({k:v for k,v in feasibility.items() if k!="live_feasibility_sha256"})
            or feasibility.get("cycle_id")!=cycle["cycle_id"] or feasibility.get("revision_sha256")!=rev["revision_sha256"]
            or feasibility.get("review_receipt_sha256")!=review["receipt_sha256"] or feasibility.get("execution_allowed") is not False
            or feasibility.get("grants_authority") is not False):
            raise ValueError("native_parallel_feasibility_binding")
        if isolation is not None and isolation.get("feasibility_sha256")!=feasibility["live_feasibility_sha256"]:
            raise ValueError("native_parallel_feasibility_snapshot_changed")
        check=feasibility.get("resource_check") or {}
        sampled=check.get("sampled_wave_capacity") if not check.get("blockers") else None
        if sampled is not None and (type(sampled) is not dict or set(sampled)!={"cpu_milli","disk_bytes"} or any(type(v) is not int or v<0 for v in sampled.values())):
            raise ValueError("native_parallel_sampled_capacity_invalid")
        def wave_admitted(ids):
            from fractions import Fraction
            if sampled is None or resources is None:
                return False
            demands=[resources[1][k] for k in ids]
            return (not any(d["cpu_ms"] and not d["elapsed_ms"] for d in demands)
                and sum((Fraction(d["cpu_ms"]*1000,d["elapsed_ms"]) for d in demands if d["elapsed_ms"]),Fraction(0))<=sampled["cpu_milli"]
                and sum(d["disk_bytes"] for d in demands)<=sampled["disk_bytes"])
    groups,held,collisions=waves(graph,(declared[0],claims) if declared else None,branches,
        resources,rev["scope_admitted"],wave_admitted=wave_admitted)
    material={"schema":"MSC-NATIVE-PARALLEL-REVIEW-1.0","cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],
        "impact_sha256":impact["live_impact_sha256"],"isolation_sha256":isolation["native_isolation_sha256"] if isolation else None,
        "review_receipt_sha256":review["receipt_sha256"],"review_waves":groups,"held_steps":held,"serialized_conflicts":collisions,
        "sampled_wave_capacity":sampled,"sampled_wave_capacity_checked":feasibility is not None,"feasibility_sha256":feasibility["live_feasibility_sha256"] if feasibility else None,
        "native_table_footprints_used":True,"physical_locks_acquired":False,"parallel_dispatch_allowed":False,
        "execution_allowed":False,"grants_authority":False}
    return {**material,"native_parallel_sha256":digest(material)}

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
