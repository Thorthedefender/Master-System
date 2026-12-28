"""PR37-133: projected deadline feasibility, not a completion guarantee."""
from datetime import timedelta
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_plan_resources import parse as resource_contract
from services.fabric.msc_plan_timing import deadlines,instant
from services.fabric.msc_parallel_plan import assess as parallel_review
from services.fabric.msc_constraint_verification import projection

SCHEMA="MSC-DEADLINE-FEASIBILITY-1.0"

def delta_ms(delta):
    return (delta.days*86400+delta.seconds)*1000+delta.microseconds//1000

def estimate(graph,times,as_of,resources,parallel):
    steps={r["id"]:r for r in graph["steps"]}
    required=set(graph["required_closure"])
    demand=resources[1] if resources is not None else {}
    duration={key:demand[key]["elapsed_ms"] if key in demand and demand[key]["elapsed_ms"]>0 else None
              for key in steps}
    earliest={}
    paths={}
    for key in graph["order"]:
        deps=steps[key]["depends_on"]
        if duration[key] is None or any(earliest[d] is None for d in deps):
            earliest[key]=None
            paths[key]=None
            continue
        parent=max(deps,key=lambda d:(earliest[d],d)) if deps else None
        earliest[key]=duration[key]+(earliest[parent] if parent is not None else 0)
        paths[key]=[*paths[parent],key] if parent is not None else [key]
    # Barrier waves deliberately model a conservative serialized batch schedule.
    # The resulting number is a projection of declared durations, not an SLA.
    wave_finish={}
    seen=set()
    elapsed=0
    schedule_known=True
    for wave in parallel["review_waves"]:
        ids=wave["step_ids"]
        if (type(ids) is not list or not ids or len(ids)!=len(set(ids)) or not set(ids)<=set(steps)
            or seen.intersection(ids) or any(not set(steps[k]["depends_on"])<=seen for k in ids)):
            raise ValueError("deadline_review_wave_binding_invalid")
        seen.update(ids)
        if any(duration[k] is None for k in ids):
            schedule_known=False
        if schedule_known:
            elapsed+=max(duration[k] for k in ids)
            for key in ids:
                wave_finish[key]=elapsed
    rows=[]
    risk_ancestors={}
    for key in graph["order"]:
        inherited=set().union(*(risk_ancestors[d] for d in steps[key]["depends_on"]))
        risk_ancestors[key]=inherited
        if key not in times:
            continue
        remaining=delta_ms(times[key]-as_of)
        lower=earliest[key]
        projected=wave_finish.get(key)
        if remaining<=0:
            status="deadline_elapsed"
        elif lower is not None and lower>remaining:
            status="critical_path_exceeds_reported_window"
        elif projected is not None and projected>remaining:
            status="review_schedule_miss_risk"
        elif lower is None or projected is None:
            status="duration_or_schedule_unknown"
        elif inherited:
            status="prerequisite_deadline_miss_risk"
        else:
            status="fits_reported_projection_only"
        if status!="fits_reported_projection_only":
            risk_ancestors[key].add(key)
        rows.append({"step_id":key,"mandatory":key in required,"deadline":times[key].isoformat(),
            "remaining_ms":remaining,"dependency_path_ms":lower,"critical_path":paths[key],
            "review_wave_finish_ms":projected,"status":status,"actual_completion_guaranteed":False})
    complete=bool(required) and all(earliest[k] is not None for k in required)
    critical=max(required,key=lambda k:(earliest[k],k)) if complete else None
    return {"rows":rows,"mandatory_critical_path_ms":earliest[critical] if critical is not None else None,
        "mandatory_critical_path":paths[critical] if critical is not None else None,
        "missing_duration_steps":sorted(k for k,v in duration.items() if v is None),
        "review_hold":bool(times),"miss_risk_steps":[r["step_id"] for r in rows
            if r["status"]!="fits_reported_projection_only"]}

def assess(goal,observations,constraints,scoped,facts,as_of):
    graph=validate(goal,observations,constraints,scoped)
    times=deadlines(observations,graph)
    resources=resource_contract(observations,graph)
    parallel=parallel_review(goal,observations,constraints,scoped,facts)
    start=instant(as_of)
    material=estimate(graph,times,start,resources,parallel)
    receipt={"schema":SCHEMA,"declared":bool(times),"as_of":start.isoformat() if times else None,
        "graph_sha256":graph.get("graph_sha256"),"parallel_sha256":parallel["parallel_sha256"],
        **material,"duration_source":"caller_reported_elapsed_ms","historical_metrics_verified":False,
        "live_capacity_verified":False,"remaining_native_work_verified":False,
        "completion_guaranteed":False,"execution_allowed":False,"grants_authority":False}
    return {**receipt,"deadline_sha256":digest(receipt)}

def known_duration_bounds(graph,resources):
    """Lower bound from known positive reported durations even when a
    prerequisite duration is missing. Unknown duration is not zero runtime."""
    steps={r["id"]:r for r in graph["steps"]}
    demands=resources[1] if resources else {}
    lower={}
    for key in graph["order"]:
        deps=steps[key]["depends_on"]
        value=demands.get(key,{}).get("elapsed_ms")
        if value is not None and (type(value) is not int or value<0):
            raise ValueError("live_deadline_duration_invalid")
        lower[key]=(value or 0)+max((lower[d] for d in deps),default=0)
    return lower

def live_review(cycle,review,parallel,now,*,feasibility=None):
    """Recompute the remaining deadline window using current server time
    and authorized native footprint review waves. Durations remain estimates.
    """
    from services.fabric.msc_plan_revision import verify_cycle_plan_revision
    rev=verify_cycle_plan_revision(cycle)
    original=verify_cycle_deadlines(cycle)
    if not original["declared"]:
        return None
    if (parallel is None or parallel.get("native_parallel_sha256")!=digest({k:v for k,v in parallel.items() if k!="native_parallel_sha256"})
        or parallel.get("cycle_id")!=cycle["cycle_id"] or parallel.get("revision_sha256")!=rev["revision_sha256"]
        or review.get("cycle_id",cycle["cycle_id"])!=cycle["cycle_id"] or review.get("execution_approval",False) is not False
        or parallel.get("parallel_dispatch_allowed",False) is not False
        or review["revision_sha256"]!=rev["revision_sha256"] or parallel.get("review_receipt_sha256")!=review["receipt_sha256"]
        or parallel.get("execution_allowed") is not False or parallel.get("grants_authority") is not False
        or now.tzinfo is None or now.utcoffset() is None or now<instant(original["as_of"])):
        raise ValueError("live_deadline_binding_or_clock")
    graph=cycle["evidence"]["plan_graph"]
    resources=resource_contract(cycle["observations"],graph)
    material=estimate(graph,deadlines(cycle["observations"],graph),now,resources,parallel)
    lower=known_duration_bounds(graph,resources)
    capacity_blockers=[]
    if feasibility is None:
        capacity_blockers=["live_capacity_evidence_missing"]
    else:
        if (feasibility.get("live_feasibility_sha256")!=digest({k:v for k,v in feasibility.items() if k!="live_feasibility_sha256"})
            or feasibility.get("cycle_id")!=cycle["cycle_id"] or feasibility.get("revision_sha256")!=rev["revision_sha256"]
            or feasibility.get("review_receipt_sha256")!=review["receipt_sha256"] or feasibility.get("execution_allowed") is not False
            or feasibility.get("grants_authority") is not False):
            raise ValueError("live_deadline_feasibility_binding")
        if parallel.get("feasibility_sha256") not in (None,feasibility["live_feasibility_sha256"]) or (parallel.get("sampled_wave_capacity_checked") is True and parallel.get("feasibility_sha256")!=feasibility["live_feasibility_sha256"]):
            raise ValueError("live_deadline_capacity_snapshot_changed")
        resource_check=feasibility.get("resource_check")
        capacity_blockers=resource_check["blockers"] if resource_check else ["live_capacity_evidence_missing"]
        if type(capacity_blockers) is not list or len(capacity_blockers)>64 or any(type(b) is not str or not 1<=len(b)<=160 for b in capacity_blockers):
            raise ValueError("live_deadline_capacity_blockers_invalid")
    # Review permission expires independently of the requested task deadline.
    expiry_candidates=[instant(review["expires_at"])] if "expires_at" in review else []
    validity=cycle["evidence"].get("decision_validity")
    if validity and validity.get("expires_at"):
        expiry_candidates.append(instant(validity["expires_at"]))
    review_end=min(expiry_candidates) if expiry_candidates else None
    window_ms=delta_ms(review_end-now) if review_end else None
    by_step={r["step_id"]:r for r in material["rows"]}
    dependencies={r["id"]:r["depends_on"] for r in graph["steps"]}
    risk={}
    for key in graph["order"]:
        inherited=any(risk[d] for d in dependencies[key])
        row=by_step.get(key)
        if row is None:
            risk[key]=inherited
            continue
        row["known_reported_duration_lower_bound_ms"]=lower[key]
        if row["remaining_ms"]>0 and lower[key]>row["remaining_ms"] and row["status"]!="critical_path_exceeds_reported_window":
            row["status"]="known_duration_lower_bound_exceeds_window"
        elif capacity_blockers and row["status"]=="fits_reported_projection_only":
            row["status"]="current_capacity_held"
        elif window_ms is not None and row["status"]=="fits_reported_projection_only" and row["review_wave_finish_ms"]>=window_ms:
            row["status"]="current_review_window_insufficient"
        elif inherited and row["status"]=="fits_reported_projection_only":
            row["status"]="prerequisite_deadline_miss_risk"
        risk[key]=inherited or row["status"]!="fits_reported_projection_only"
    material["miss_risk_steps"]=[r["step_id"] for r in material["rows"] if r["status"]!="fits_reported_projection_only"]
    result={"schema":"MSC-LIVE-DEADLINE-REVIEW-1.0","cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],
        "candidate_deadline_sha256":original["deadline_sha256"],"native_parallel_sha256":parallel["native_parallel_sha256"],
        "review_receipt_sha256":review["receipt_sha256"],"checked_at":now.isoformat(),**material,
        "live_feasibility_sha256":feasibility["live_feasibility_sha256"] if feasibility else None,
        "current_capacity_blockers":capacity_blockers,"current_review_window_remaining_ms":window_ms,
        "current_review_window_expires_at":review_end.isoformat() if review_end else None,"physical_capacity_reserved":False,
        "duration_source":"caller_reported_elapsed_ms","historical_metrics_verified":False,"completion_guaranteed":False,
        "execution_allowed":False,"grants_authority":False}
    return {**result,"live_deadline_sha256":digest(result)}

def verify_cycle_deadlines(cycle):
    ev=cycle["evidence"]
    actual=ev["deadline_feasibility"]
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]),
        actual["as_of"] or "2000-01-01T00:00:00+00:00")
    if canonical(expected)!=canonical(actual):
        raise ValueError("deadline_feasibility_receipt_mismatch")
    return expected
