"""PR37-105: fresh, revision-bound native read preflight.

Separate from immutable candidate reasoning receipts. Only the world.state
read contract has a native probe here. No generic operation callback, mutation,
worker allocation or execution authorization is provided.
"""
import json
import os
import sqlite3
import stat
import time
from fractions import Fraction
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_approval import ID,HEX,unique,expiry,store_or_check
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_plan_resources import parse,aggregate,DIMENSIONS
from services.fabric.msc_plan_alternatives import estimates
from services.fabric.msc_numerical_verification import Unverified
from services.fabric.msc_constraint_verification import projection
from services.fabric.msc_context_budget import canonical
from services.fabric import msc_resource_reservations as reservations
from services.fabric import msc_autonomy_resource_admission as host
from services.system.msc_master_capabilities import REGISTRY
from services.system.msc_cross_store_snapshot import store_available

SCHEMA="MSC-LIVE-PLAN-FEASIBILITY-1.0"
ENV="MSC_MASTER_STEP_PREFLIGHT_GRANTS"
KEYS={"review_grant_id","review_grant_fingerprint","cycle_id","revision_sha256","scope_sha256",
      "step_id","capability_id","capability_revision","inputs","expires_at"}
SUPPORTED={"world.state":"/api/world/state","world.subscription":"/api/world/subscription"}
MAX_PREFLIGHT_SECONDS=5

def policy(environ=None):
    raw=(os.environ if environ is None else environ).get(ENV,"[]")
    try:
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>128:
            raise ValueError()
        seen=set()
        for row in rows:
            if type(row) is not dict or set(row)!=KEYS:
                raise ValueError()
            if any(type(row[k]) is not str or not ID.fullmatch(row[k]) for k in ("review_grant_id","cycle_id","step_id")):
                raise ValueError()
            if any(type(row[k]) is not str or not HEX.fullmatch(row[k]) for k in ("review_grant_fingerprint","revision_sha256","scope_sha256")):
                raise ValueError()
            if row["capability_id"] not in SUPPORTED or type(row["capability_revision"]) is not int or row["capability_revision"]!=1:
                raise ValueError()
            inputs=row["inputs"]
            if not valid_inputs(row["capability_id"],inputs):
                raise ValueError()
            expiry(row["expires_at"])
            key=(row["cycle_id"],row["revision_sha256"],row["step_id"])
            if key in seen:
                raise ValueError()
            seen.add(key)
        return rows
    except (ValueError,TypeError,OverflowError,RecursionError):
        raise PermissionError("step_preflight_policy_invalid") from None

def match(rows,cycle,revision,review,step,now):
    binding={"review_grant_id":review["grant_id"],"review_grant_fingerprint":review["grant_fingerprint"],
        "cycle_id":cycle["cycle_id"],"revision_sha256":revision["revision_sha256"],
        "scope_sha256":revision["scope_sha256"],"step_id":step["id"],
        "capability_id":step["capability_id"],"capability_revision":step["capability_revision"]}
    matches=[r for r in rows if all(r[k]==v for k,v in binding.items()) and now<expiry(r["expires_at"])<=expiry(review["expires_at"])]
    return matches[0] if len(matches)==1 else None

def valid_inputs(capability,inputs):
    return type(inputs) is dict and (capability=="world.subscription" and not inputs
        or capability=="world.state" and set(inputs)=={"limit"} and type(inputs["limit"]) is int and 1<=inputs["limit"]<=200)

def probe_world(engine,inputs,*,capability="world.state",review_deadline=None):
    """Check a supported native read contract; never return entity/event data."""
    if not valid_inputs(capability,inputs):
        raise ValueError("world_probe_input_invalid")
    from services.fabric.msc_world_model import WorldModelStore
    world=getattr(engine,"world",None)
    if not isinstance(world,WorldModelStore) or not store_available("world_model"):
        raise ValueError("world_native_store_unavailable")
    path=Path(world.db_path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("world_native_store_unavailable")
    before=path.stat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1:
        raise ValueError("world_native_store_aliased")
    deadline=min(time.monotonic()+.5,review_deadline) if review_deadline is not None else time.monotonic()+.5
    remaining=deadline-time.monotonic()
    if remaining<=0:
        raise ValueError("world_probe_review_budget_exhausted")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=min(.25,remaining))) as con:
        con.execute("PRAGMA query_only=ON")
        con.set_progress_handler(lambda: int(time.monotonic()>=deadline),1000)
        before_version=con.execute("PRAGMA data_version").fetchone()[0]
        con.execute("BEGIN")
        schema=con.execute("PRAGMA schema_version").fetchone()[0]
        row=con.execute("SELECT revision FROM world_snapshot_revision WHERE singleton=1").fetchone()
        if row is None or type(row[0]) is not int or row[0]<0:
            raise ValueError("world_revision_unavailable")
        extra={}
        if capability=="world.state":
            for table in ("world_entities","world_relations","world_predictions","world_events"):
                con.execute("SELECT 1 FROM "+table+" LIMIT ?",(inputs["limit"],)).fetchall()
        else:
            from services.fabric import msc_world_subscription as subscription
            cursor,head=subscription.position(con)
            if cursor<head:
                next_row=con.execute("""SELECT f.sequence FROM world_subscription_feed f
                    JOIN world_events e ON e.event_id=f.event_id AND e.event_type=f.event_type
                    WHERE f.sequence=?""",(cursor+1,)).fetchone()
                if next_row is None:
                    raise ValueError("world_subscription_next_event_missing")
            extra={"subscription_cursor":cursor,"subscription_head":head,"subscription_next_event_checked":cursor<head}
        con.rollback()
        if (con.execute("SELECT revision FROM world_snapshot_revision WHERE singleton=1").fetchone()!=row
            or con.execute("PRAGMA schema_version").fetchone()[0]!=schema
            or con.execute("PRAGMA data_version").fetchone()[0]!=before_version):
            raise ValueError("world_probe_snapshot_changed")
        after=path.stat()
        if (before.st_dev,before.st_ino)!=(after.st_dev,after.st_ino) or time.monotonic()>=deadline:
            raise ValueError("world_probe_changed_or_timed_out")
    return {"native_store_readable":True,"world_revision":row[0],
            "input_sha256":digest(inputs),"full_operation_executed":False,**extra}

def cumulative_headroom(sample,active_reviews,demands):
    """Conservative simultaneous demand across logical review reservations."""
    host.validate(sample)
    if type(active_reviews) is not int or active_reviews<0:
        raise ValueError("resource_active_count_invalid")
    from services.fabric.msc_plan_resources import vector
    vectors=[vector(d) for d in demands]
    if len(vectors)>reservations.MAX_ACTIVE+1:
        raise ValueError("resource_demand_count_invalid")
    needed=active_reviews+max(1,len(vectors))
    spare=max(0,sample["cpu_capacity_milli"]-sample["cpu_load_milli"]-needed*host.CPU_PER_REVIEW)
    disk=max(0,sample["disk_free_bytes"]-host.MIN_DISK-needed*host.DISK_PER_REVIEW)
    blockers=[]
    if sample["cpu_capacity_milli"]-sample["cpu_load_milli"]<needed*host.CPU_PER_REVIEW:
        blockers.append("cumulative_review_cpu_overhead_exceeds_sampled_headroom")
    if sample["memory_available_bytes"]<host.MIN_MEMORY+needed*host.MEMORY_PER_REVIEW:
        blockers.append("cumulative_review_memory_overhead_exceeds_sampled_headroom")
    if sample["disk_free_bytes"]<host.MIN_DISK+needed*host.DISK_PER_REVIEW:
        blockers.append("cumulative_review_disk_overhead_exceeds_sampled_headroom")
    if any(d["cpu_ms"] and not d["elapsed_ms"] for d in vectors):
        blockers.append("positive_cpu_with_zero_elapsed_budget")
    rate=sum((Fraction(d["cpu_ms"]*1000,d["elapsed_ms"]) for d in vectors if d["elapsed_ms"]),Fraction(0))
    if rate>spare:
        blockers.append("cumulative_cpu_demand_exceeds_sampled_headroom")
    if sum(d["disk_bytes"] for d in vectors)>disk:
        blockers.append("cumulative_disk_demand_exceeds_sampled_headroom")
    return blockers

def resource_check(con,cycle,revision,review,graph,now):
    """Validate current logical reservations plus actual local headroom."""
    blockers=[]
    parsed=parse(cycle["observations"],graph)
    if parsed is None:
        return {"blockers":["resource_envelope_missing"],"sample":None,"reservation_sha256":None}
    limits,demands=parsed
    total=aggregate(graph["order"],limits,demands)
    if total["review_hold"]:
        return {"blockers":["resource_envelope_held"],"sample":None,"reservation_sha256":None}
    demand=total["total_reported_demand"]
    if demand["effect_count"]!=0:
        blockers.append("read_preflight_effect_budget_nonzero")
    reservation=None
    capacity_sha=None
    other_demands=[]
    try:
        capacity=reservations.policy()
        capacity_sha=digest(capacity)
        active=con.execute(reservations.SELECT+" WHERE status='active' ORDER BY cycle_id LIMIT ?",(reservations.MAX_ACTIVE+1,)).fetchall()
        if len(active)>reservations.MAX_ACTIVE:
            raise ValueError("reservation_count_exceeded")
        used={k:0 for k in DIMENSIONS}
        for row in active:
            r=reservations.verify(row)
            if reservations.stamp(now)<row[6] or r["capacity_policy_sha256"]!=digest(capacity):
                raise ValueError("reservation_policy_or_clock_changed")
            if reservations.stamp(now)<r["expires_at"]:
                reservations.require_active_approval(con,r,now)
            # Expired rows cannot provide coverage. Retain their demand until
            # normal reconciliation releases them, conservatively.
            for k in DIMENSIONS:
                used[k]+=r["demand"][k]
            if r["cycle_id"]!=cycle["cycle_id"]:
                other_demands.append(r["demand"])
            if r["cycle_id"]==cycle["cycle_id"] and reservations.stamp(now)<r["expires_at"]:
                if (r["revision_sha256"]!=revision["revision_sha256"] or r["scope_sha256"]!=revision["scope_sha256"]
                    or r["review_receipt_sha256"]!=review["receipt_sha256"] or r["demand"]!=demand
                    or expiry(r["expires_at"])>expiry(review["expires_at"])
                    or r["resource_receipt_sha256"]!=cycle["evidence"]["plan_resources"]["resource_sha256"]):
                    raise ValueError("reservation_binding_changed")
                reservation=r["reservation_sha256"]
        if any(used[k]>capacity[k] for k in DIMENSIONS):
            blockers.append("logical_capacity_exceeded")
        if reservation is None:
            blockers.append("current_logical_reservation_missing")
    except (PermissionError,ValueError,TypeError,KeyError,sqlite3.Error):
        blockers.append("logical_capacity_unverified")
        reservation=None
        capacity_sha=None
    sample=None
    active_reviews=None
    wave_capacity=None
    try:
        measured=host.inspect(con,now)
        sample=measured["sample"]
        active_reviews=measured["active_reservations"]
        if measured["blockers"]:
            blockers.append("host_review_headroom_insufficient")
        blockers.extend(cumulative_headroom(sample,active_reviews,[*other_demands,demand]))
        needed=active_reviews+max(1,len(other_demands)+1)
        other_rate=sum((Fraction(d["cpu_ms"]*1000,d["elapsed_ms"]) for d in other_demands if d["elapsed_ms"]),Fraction(0))
        wave_capacity={"cpu_milli":max(0,int(sample["cpu_capacity_milli"]-sample["cpu_load_milli"]-needed*host.CPU_PER_REVIEW-other_rate)),
            "disk_bytes":max(0,sample["disk_free_bytes"]-host.MIN_DISK-needed*host.DISK_PER_REVIEW-sum(d["disk_bytes"] for d in other_demands))}
        spare=max(0,sample["cpu_capacity_milli"]-sample["cpu_load_milli"]-needed*host.CPU_PER_REVIEW)
        if demand["cpu_ms"]*1000>spare*demand["elapsed_ms"]:
            blockers.append("reported_cpu_demand_exceeds_sampled_headroom")
        if demand["disk_bytes"]>max(0,sample["disk_free_bytes"]-host.MIN_DISK-needed*host.DISK_PER_REVIEW):
            blockers.append("reported_disk_demand_exceeds_sampled_headroom")
    except (PermissionError,ValueError,TypeError,KeyError,OSError,sqlite3.Error):
        sample=None
        blockers.append("host_capacity_measurement_unavailable")
    return {"blockers":sorted(set(blockers)),"sample":sample,"active_autonomy_reviews":active_reviews,
            "reservation_sha256":reservation,"capacity_policy_sha256":capacity_sha,"sampled_wave_capacity":wave_capacity if not blockers else None}

def inspect(con,engine,cycle,review,now,*,review_deadline=None):
    """Caller owns the native transaction and freshly authenticated review."""
    if not con.in_transaction or not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise PermissionError("step_preflight_transaction_or_clock_required")
    revision=verify_cycle_plan_revision(cycle)
    if (review["cycle_id"]!=cycle["cycle_id"] or review["revision_sha256"]!=revision["revision_sha256"]
        or review["scope_sha256"]!=revision["scope_sha256"] or revision["scope_admitted"] is not True):
        raise PermissionError("step_preflight_review_binding_changed")
    store_or_check(con,review,record=False,now=now)
    graph=cycle["evidence"]["plan_graph"]
    static=cycle["evidence"]["plan_feasibility"]
    static_rows={r["step_id"]:r for r in static["steps"]}
    steps={r["id"]:r for r in graph["steps"]}
    if (len(static_rows)!=len(static["steps"]) or len(steps)!=len(graph["steps"])
        or len(graph["order"])!=len(steps) or set(static_rows)!=set(steps) or set(graph["order"])!=set(steps)):
        raise ValueError("step_preflight_inventory_changed")
    preceding=set()
    for key in graph["order"]:
        deps=steps[key]["depends_on"]
        if type(deps) is not list or len(deps)!=len(set(deps)) or not set(deps)<=preceding:
            raise ValueError("step_preflight_dependency_order_changed")
        preceding.add(key)
    started=time.monotonic()
    deadline=min(started+MAX_PREFLIGHT_SECONDS,review_deadline) if review_deadline is not None else started+MAX_PREFLIGHT_SECONDS
    grants=policy()
    estimate_blocker=False
    if graph["declared"]:
        facts=projection(cycle["logic"],cycle["evidence"],cycle["contradiction_graph"],cycle["observations"])
        reported={k:v for k,v in cycle["observations"].items() if k in facts and canonical(v)==canonical(facts[k])}
        try:
            estimates(graph["order"],steps,reported)
        except Unverified:
            estimate_blocker=True
    resources=resource_check(con,cycle,revision,review,graph,now) if graph["declared"] else None
    results={};descriptors={}
    for key in graph["order"]:
        step=steps[key]
        cap=REGISTRY.by_id.get(step["capability_id"])
        descriptors[key]=cap
        matched=cap is not None and cap.lifecycle=="active" and cap.revision==step["capability_revision"]
        grant=match(grants,cycle,revision,review,step,now) if matched else None
        blockers=[]
        probe=None
        if not matched:
            blockers.append("capability_descriptor_unavailable")
        if not matched or cap.capability_id not in SUPPORTED or cap.method!="GET" or cap.route!=SUPPORTED[cap.capability_id]:
            blockers.append("native_read_probe_unsupported")
        if grant is None:
            blockers.append("exact_step_preflight_grant_missing")
        if not static_rows[key]["declared_inputs_bounded"] or graph["review_hold"]:
            blockers.append("candidate_contract_held")
        if estimate_blocker:
            blockers.append("aggregate_cost_or_risk_unverified")
        if resources is not None:
            blockers.extend(resources["blockers"])
        if time.monotonic()>=deadline:
            blockers.append("preflight_time_budget_exhausted")
        if any(not results[d]["native_read_preflight_passed"] for d in step["depends_on"]):
            blockers.append("prerequisite_preflight_held")
        if not blockers:
            try:
                probe=probe_world(engine,grant["inputs"],capability=cap.capability_id,review_deadline=deadline)
            except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,RuntimeError):
                blockers.append("native_read_probe_failed")
        if not blockers and (type(probe) is not dict or probe.get("native_store_readable") is not True):
            blockers.append("native_read_probe_unverified")
        results[key]={"step_id":key,"capability_id":step["capability_id"],"capability_revision":step["capability_revision"],
            "descriptor_matched":matched,"step_preflight_grant_verified":grant is not None,
            "step_preflight_grant_sha256":digest(grant) if grant else None,
            "probe_inputs_verified":grant is not None,"probe":probe,"blockers":sorted(set(blockers)),
            "native_read_preflight_passed":not blockers,"execution_grant_verified":False,"dispatch_allowed":False}
    finished=datetime.now(timezone.utc)
    if time.monotonic()>=deadline:
        for result in results.values():
            result["native_read_preflight_passed"]=False
            result["blockers"]=sorted(set(result["blockers"])|{"preflight_time_budget_exhausted"})
    if finished<now or finished>=expiry(review["expires_at"]) or policy()!=grants:
        raise PermissionError("step_preflight_grant_or_clock_changed")
    if resources and resources.get("capacity_policy_sha256") is not None and digest(reservations.policy())!=resources["capacity_policy_sha256"]:
        raise PermissionError("step_preflight_capacity_policy_changed")
    for key,result in results.items():
        if REGISTRY.by_id.get(steps[key]["capability_id"])!=descriptors[key]:
            raise PermissionError("step_preflight_descriptor_changed")
        if result["step_preflight_grant_verified"] and match(grants,cycle,revision,review,steps[key],finished) is None:
            raise PermissionError("step_preflight_grant_expired")
    if resources and resources.get("reservation_sha256") is not None:
        reservation=con.execute(reservations.SELECT+" WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()
        if reservation is None or reservation[3]!="active" or reservations.stamp(finished)>=reservation[2] or reservations.verify(reservation)["reservation_sha256"]!=resources["reservation_sha256"]:
            raise PermissionError("step_preflight_logical_reservation_changed")
        reservations.require_active_approval(con,reservations.verify(reservation),finished)
    store_or_check(con,review,record=False,now=finished)
    final=datetime.now(timezone.utc)
    if final<finished or final>=expiry(review["expires_at"]) or policy()!=grants or any(result["step_preflight_grant_verified"] and match(grants,cycle,revision,review,steps[key],final) is None for key,result in results.items()):
        raise PermissionError("step_preflight_final_grant_or_clock_changed")
    if resources and resources.get("reservation_sha256") is not None and (reservations.stamp(final)>=reservation[2] or con.execute(reservations.SELECT+" WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()!=reservation):
        raise PermissionError("step_preflight_final_reservation_changed")
    if time.monotonic()>=deadline:
        for result in results.values():
            result["native_read_preflight_passed"]=False
            result["blockers"]=sorted(set(result["blockers"])|{"preflight_time_budget_exhausted"})
    finished=final
    mandatory=[k for k in graph["required_closure"] if not results[k]["native_read_preflight_passed"]]
    material={"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"revision_sha256":revision["revision_sha256"],
        "review_receipt_sha256":review["receipt_sha256"],"checked_at":now.isoformat(),"finished_at":finished.isoformat(),
        "step_checks":list(results.values()),"mandatory_held_steps":mandatory,"resource_check":resources,
        "mandatory_native_read_preflight_passed":bool(graph["declared"] and not mandatory),
        "all_native_read_preflights_passed":bool(results and all(r["native_read_preflight_passed"] for r in results.values())),
        "physical_capacity_reserved":False,"cross_store_atomic":False,"actual_feasibility_verified":False,
        "activation_allowed":False,"execution_allowed":False,"grants_authority":False}
    return {**material,"live_feasibility_sha256":digest(material)}
