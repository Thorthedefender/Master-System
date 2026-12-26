"""PR37-107: authenticated, read-only native impact enumeration.

The immutable candidate preview is unchanged. This adapter reports a point-in-
time world-store footprint, not a dispatch grant or a verified future effect.
No native write method, fabric pulse, freshness update or external callback
is invoked.
"""
import json
import os
import sqlite3
import stat
import time
from contextlib import closing,contextmanager
from datetime import datetime,timezone
from pathlib import Path
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_plan_approval import ID,HEX,unique,expiry,store_or_check
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_plan_impact import verify_cycle_impact
from services.fabric.msc_decision_scope import parse as parse_targets
from services.fabric.msc_context_relevance import scope_allowed,overlap
from services.fabric.msc_live_plan_feasibility import KEYS,match
from services.fabric.msc_world_model import WorldModelStore,_safe,_merge_state
from services.fabric import msc_temporal_context as temporal
from services.system.msc_master_capabilities import REGISTRY
from services.system.msc_cross_store_snapshot import store_available

SCHEMA="MSC-LIVE-PLAN-IMPACT-1.0"
ENV="MSC_MASTER_STEP_IMPACT_GRANTS"
SUPPORTED={"world.state":("GET","/api/world/state"),"world.subscription":("GET","/api/world/subscription"),"world.observe":("POST","/api/world/observe")}
MAX_STATE_BYTES=16384
MAX_ROW_BYTES=262144
MAX_SECONDS=3
# Same complete selection order as WorldModelStore.state, including its stable ID tie-breakers.
READS=(
    ("world_entities",("entity_id",),("salience DESC","updated_at DESC","entity_id")),
    ("world_relations",("source_id","predicate","target_id"),("confidence DESC","updated_at DESC","source_id","predicate","target_id")),
    ("world_predictions",("prediction_id",),("created_at DESC","prediction_id")),
    ("world_events",("event_id",),("created_at DESC","event_id")),
)

def inputs_valid(cap,inputs):
    if type(inputs) is not dict:
        raise ValueError("impact_inputs_invalid")
    if cap=="world.subscription":
        if inputs: raise ValueError("impact_subscription_inputs_invalid")
        return
    if cap=="world.state":
        if set(inputs)!={"limit"} or type(inputs["limit"]) is not int or not 1<=inputs["limit"]<=200:
            raise ValueError("impact_read_limit_invalid")
        return
    if cap!="world.observe" or set(inputs)!={"entity_id","kind","name","state","expected_revision"}:
        raise ValueError("impact_observe_inputs_invalid")
    if type(inputs["entity_id"]) is not str or not ID.fullmatch(inputs["entity_id"]):
        raise ValueError("impact_entity_id_invalid")
    for key,limit in (("kind",80),("name",240)):
        value=inputs[key]
        if type(value) is not str or not 1<=len(value)<=limit or value!=value.strip() or any(ord(c)<32 for c in value):
            raise ValueError("impact_entity_identity_invalid")
    if inputs["kind"]!=inputs["kind"].lower() or type(inputs["expected_revision"]) is not int or not 0<=inputs["expected_revision"]<2**63-2:
        raise ValueError("impact_revision_or_kind_invalid")
    state=inputs["state"]
    if type(state) is not dict or len(canonical(state))>MAX_STATE_BYTES or canonical(_safe(state))!=canonical(state):
        raise ValueError("impact_state_outside_native_bounds")

def policy(environ=None):
    raw=(os.environ if environ is None else environ).get(ENV,"[]")
    try:
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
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
            if type(row["capability_revision"]) is not int or row["capability_revision"]!=1:
                raise ValueError()
            inputs_valid(row["capability_id"],row["inputs"])
            expiry(row["expires_at"])
            key=(row["cycle_id"],row["revision_sha256"],row["step_id"])
            if key in seen:
                raise ValueError()
            seen.add(key)
        return rows
    except (ValueError,TypeError,OverflowError,RecursionError):
        raise PermissionError("impact_preview_policy_invalid") from None

@contextmanager
def snapshot(engine,deadline):
    world=getattr(engine,"world",None)
    if not isinstance(world,WorldModelStore) or not store_available("world_model"):
        raise ValueError("impact_world_unavailable")
    path=Path(world.db_path)
    before=path.stat()
    if path.is_symlink() or not stat.S_ISREG(before.st_mode) or before.st_nlink!=1:
        raise ValueError("impact_world_path_invalid")
    remaining=deadline-time.monotonic()
    if remaining<=0:
        raise ValueError("impact_snapshot_review_budget_exhausted")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=min(.25,remaining))) as con:
        con.row_factory=sqlite3.Row
        con.execute("PRAGMA query_only=ON")
        con.set_progress_handler(lambda: int(time.monotonic()>=deadline),1000)
        before_version=con.execute("PRAGMA data_version").fetchone()[0]
        con.execute("BEGIN")
        revision=world._snapshot_revision(con)
        schema_version=con.execute("PRAGMA schema_version").fetchone()[0]
        yield con,revision,world
        after=path.stat()
        if (before.st_dev,before.st_ino)!=(after.st_dev,after.st_ino) or time.monotonic()>=deadline:
            raise ValueError("impact_snapshot_changed_or_timed_out")
        con.rollback()
        # A second read after releasing the pinned snapshot detects committed
        # world changes during enumeration. It is not a lock on future writes.
        if (world._snapshot_revision(con)!=revision or con.execute("PRAGMA schema_version").fetchone()[0]!=schema_version
            or con.execute("PRAGMA data_version").fetchone()[0]!=before_version):
            raise ValueError("impact_world_revision_or_schema_changed")

def read_footprint(con,inputs):
    inputs_valid("world.state",inputs)
    limit=inputs["limit"]
    tables=[]
    for table,ids,order in READS:
        order_keys=tuple(x.split()[0] for x in order)
        fields=tuple(dict.fromkeys(ids+order_keys))
        # Avoid loading oversized legacy identities or ordering values. Keep
        # native ordering on the underlying columns, not the bounded aliases.
        columns=",".join(f"CASE WHEN length(CAST({k} AS BLOB))<=4096 THEN {k} END AS {k}" for k in fields)
        rows=con.execute("SELECT "+columns+" FROM "+table+" ORDER BY "+",".join(table+"."+x for x in order)+" LIMIT ?",(limit+1,)).fetchall()
        if any(r[k] is None for r in rows for k in fields):
            raise ValueError("impact_read_identity_or_order_budget")
        ambiguous=len(rows)>limit and all(rows[limit-1][k]==rows[limit][k] for k in order_keys)
        total=con.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]
        tables.append({"table":table,"returned_record_count":min(limit,len(rows)),"total_records":total,
            "selection_boundary_ambiguous":ambiguous,
            "selected_identity_sha256":None if ambiguous else digest(sorted([[r[k] for k in ids] for r in rows[:limit]]))})
    # The native summary also aggregates the predictions table, and temporal
    # and freshness metadata are read for selected entities/relations.
    return {"effect":"read_only","tables":tables,"returned_record_count":sum(r["returned_record_count"] for r in tables),
        "expected_affected_record_count":0,"selected_identity_inventory_exact":not any(r["selection_boundary_ambiguous"] for r in tables),
        "additional_read_dependencies":["world_temporal_observations","in_memory_freshness"],
        "full_route_executed":False,"project_isolation_verified":False,
        "expected_world_writes":[],"expected_external_effects":[]}

def subscription_footprint(con,inputs):
    inputs_valid("world.subscription",inputs)
    from services.fabric.msc_world_subscription import position
    cursor,head=position(con)
    return {"effect":"read_only","expected_affected_record_count":0,
        "tables":[{"table":"world_subscription_checkpoint","returned_record_count":1},
                  {"table":"world_subscription_feed","aggregate_read":True},
                  {"table":"sqlite_sequence","aggregate_read":True}],
        "cursor":cursor,"head":head,"sequence_lag":head-cursor,
        "selected_identity_inventory_exact":True,"full_route_executed":False,
        "expected_world_writes":[],"expected_external_effects":[],"project_isolation_verified":False}

def native_footprint(con,revision,world,step,inputs,goal,targets):
    if step["capability_id"]=="world.state":
        return read_footprint(con,inputs)
    if step["capability_id"]=="world.subscription":
        return subscription_footprint(con,inputs)
    if step["capability_id"]=="world.observe":
        return observe_footprint(con,revision,world,inputs,goal,targets)
    raise ValueError("impact_adapter_unavailable")

def verify_observe_triggers(con):
    """Reject unexpected trigger side effects rather than claiming a full footprint."""
    expected={}
    for table in ("world_entities","world_events"):
        for action in ("INSERT","UPDATE","DELETE"):
            name=f"revision_{table}_{action.lower()}"
            expected[name]=f"CREATE TRIGGER {name} AFTER {action} ON {table} BEGIN UPDATE world_snapshot_revision SET revision=revision+1 WHERE singleton=1; END"
    expected["world_subscription_capture"]="CREATE TRIGGER world_subscription_capture AFTER INSERT ON world_events BEGIN INSERT INTO world_subscription_feed(event_id,event_type) VALUES(NEW.event_id,NEW.event_type); END"
    def normalized(sql):
        return "".join(sql.lower().split()).replace("ifnotexists","")
    rows=con.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND tbl_name IN ('world_entities','world_events','world_snapshot_revision','world_subscription_feed') LIMIT 16").fetchall()
    if {r["name"]:normalized(r["sql"]) for r in rows}!= {k:normalized(v) for k,v in expected.items()}:
        raise ValueError("impact_native_trigger_contract_changed")
    from services.fabric.msc_world_subscription import position
    _,head=position(con)
    if head>=2**63-1:
        raise ValueError("impact_subscription_capacity_exhausted")

def observe_footprint(con,revision,world,inputs,goal,target_ids):
    inputs_valid("world.observe",inputs)
    eid=inputs["entity_id"]
    if target_ids!=[eid] or inputs["expected_revision"]!=revision:
        raise ValueError("impact_observe_target_or_revision_mismatch")
    # Resolve both native identity paths. Unlike legacy observe, this preview
    # refuses a fallback to a different ID or a mismatched kind/name.
    # Bound existing payload before decoding it.
    columns="entity_id,kind,name,length(CAST(state_json AS BLOB)) AS state_bytes"
    by_id=con.execute("SELECT "+columns+" FROM world_entities WHERE entity_id=?",(eid,)).fetchone()
    by_name=con.execute("SELECT entity_id FROM world_entities WHERE kind=? AND name=?",(inputs["kind"],inputs["name"])).fetchone()
    if (by_id is not None and (by_id["kind"],by_id["name"])!=(inputs["kind"],inputs["name"])) or (by_name is not None and by_name["entity_id"]!=eid):
        raise ValueError("impact_observe_identity_conflict")
    if by_id is not None and by_id["state_bytes"]>MAX_ROW_BYTES:
        raise ValueError("impact_existing_state_budget")
    existing=world._entity(con.execute("SELECT * FROM world_entities WHERE entity_id=?",(eid,)).fetchone()) if by_id is not None else None
    # Same native temporal gate: a legacy observation cannot overwrite a
    # temporally tracked entity without metadata. Temporal writes are not
    # supported by this adapter.
    temporal.check_write(con,eid,None,existing)
    verify_observe_triggers(con)
    proposed=_merge_state(existing["state"],_safe(inputs["state"])) if existing else _safe(inputs["state"])
    candidate={"entity_id":eid,"kind":inputs["kind"],"name":inputs["name"],"state":proposed,
        "source_kind":None,"source_ref":None}
    if (existing is not None and (not scope_allowed(existing) or not overlap(goal,existing))) or not scope_allowed(candidate) or not overlap(goal,candidate):
        raise PermissionError("impact_observe_scope_denied")
    if len(canonical(proposed))>MAX_ROW_BYTES:
        raise ValueError("impact_projected_state_budget")
    return {"effect":"potential_mutation","expected_affected_record_count":1,"target_identity_sha256":digest(eid),
        "existing_target_count":int(existing is not None),"expected_entity_operation":"update" if existing else "insert",
        "before_state_sha256":digest(existing["state"]) if existing else None,"expected_state_sha256":digest(proposed),
        "state_changed":existing is None or canonical(existing["state"])!=canonical(proposed),
        "expected_world_writes":[{"table":"world_entities","operation":"update" if existing else "insert","count":1},
            {"table":"world_events","operation":"insert","count":1},
            {"table":"world_subscription_feed","operation":"insert","count":1},
            {"table":"world_snapshot_revision","operation":"update","count":1,"write_operations":2},
            {"table":"sqlite_sequence","operation":"advance_allocator","count":1}],
        "expected_revision_increment":2,"expected_metadata_update":True,
        "expected_external_effects":["in_memory_freshness_update"]+(["fabric_sensor_fusion_pulse"] if world.fabric is not None else []),
        "cross_store_effect_count_verified":False,"full_route_executed":False,"project_isolation_verified":False}

def inspect(con,engine,cycle,review,now,*,compensation_step_id=None,review_deadline=None):
    if not con.in_transaction or not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise PermissionError("impact_preview_transaction_or_clock_required")
    rev=verify_cycle_plan_revision(cycle)
    if (rev["scope_admitted"] is not True or review["cycle_id"]!=cycle["cycle_id"]
        or review["revision_sha256"]!=rev["revision_sha256"] or review["scope_sha256"]!=rev["scope_sha256"]):
        raise PermissionError("impact_preview_review_binding_changed")
    store_or_check(con,review,record=False,now=now)
    static=verify_cycle_impact(cycle)
    graph=cycle["evidence"]["plan_graph"]
    steps={s["id"]:s for s in graph["steps"]}
    rows={s["step_id"]:s for s in static["steps"]}
    if len(steps)!=len(graph["steps"]) or len(rows)!=len(static["steps"]) or len(graph["order"])!=len(steps) or set(steps)!=set(rows) or set(steps)!=set(graph["order"]):
        raise ValueError("impact_preview_inventory_changed")
    grants=policy()
    targets=parse_targets(cycle["observations"],graph)
    target_map=targets["steps"] if targets else {}
    results={}
    matched_grants={}
    for key in graph["order"]:
        step=steps[key]
        cap=REGISTRY.by_id.get(step["capability_id"])
        supported=cap is not None and cap.lifecycle=="active" and cap.revision==step["capability_revision"] and SUPPORTED.get(cap.capability_id)==(cap.method,cap.route)
        grant=match(grants,cycle,rev,review,step,now) if supported else None
        blockers=[]
        if not supported: blockers.append("native_impact_adapter_unsupported")
        if grant is None: blockers.append("exact_impact_preview_grant_missing")
        # A held plan still needs a read-only impact preview. Its original
        # blockers remain visible; the preview never lifts them.
        if step["capability_id"]=="world.observe" and (not targets or len({i for ids in target_map.values() for i in ids})>targets["maximum_records"]):
            blockers.append("declared_target_budget_missing_or_exceeded")
        if grant is not None and not blockers: matched_grants[key]=grant
        results[key]={"step_id":key,"capability_id":step["capability_id"],"grant_sha256":digest(grant) if grant else None,
            "reported_estimate":rows[key]["reported_estimate"],"reported_resource_envelope":rows[key]["reported_resource_envelope"],
            "candidate_blockers":rows[key]["blockers"],"native_footprint":None,"blockers":blockers,
            "native_footprint_available":False,"actual_effect_verified":False,"execution_allowed":False}
    revision=None
    if matched_grants:
        try:
            with snapshot(engine,min(time.monotonic()+MAX_SECONDS,review_deadline) if review_deadline is not None else time.monotonic()+MAX_SECONDS) as (world_con,revision,world):
                retained=cycle.get("world_context",{}).get("snapshot") or {}
                if type(retained.get("revision")) is not int or retained["revision"]!=revision:
                    raise ValueError("impact_retained_world_revision_changed")
                for key in graph["order"]:
                    if key not in matched_grants: continue
                    step=steps[key]
                    result=results[key]
                    if any(not results[d]["native_footprint_available"] for d in step["depends_on"]):
                        result["blockers"].append("prerequisite_impact_unavailable")
                        continue
                    try:
                        inputs=matched_grants[key]["inputs"]
                        result["native_footprint"]=native_footprint(world_con,revision,world,step,inputs,cycle["goal"],target_map.get(key,[]))
                        result["native_footprint_available"]=True
                        if step["capability_id"]=="world.observe":
                            from services.fabric.msc_native_rollback_rehearsal import rehearse
                            try:
                                result["isolated_transaction_rollback"]=rehearse(world_con,revision,inputs,result["native_footprint"])
                                if not result["isolated_transaction_rollback"]["isolated_transaction_rollback_passed"]:
                                    result["blockers"].append("isolated_native_transaction_rollback_failed")
                            except (ValueError,TypeError,KeyError,sqlite3.Error,RuntimeError):
                                result["blockers"].append("isolated_native_transaction_rollback_unavailable")
                        if step["capability_id"]=="world.observe" and key==compensation_step_id:
                            from services.fabric.msc_native_rollback_rehearsal import committed_rehearse
                            try:
                                result["isolated_committed_compensation"]=committed_rehearse(world_con,revision,inputs,result["native_footprint"])
                                if not result["isolated_committed_compensation"]["isolated_committed_compensation_passed"]:
                                    result["blockers"].append("isolated_committed_compensation_failed")
                            except (ValueError,TypeError,KeyError,sqlite3.Error,RuntimeError,PermissionError):
                                result["blockers"].append("isolated_committed_compensation_unavailable")
                        if result["native_footprint"].get("selected_identity_inventory_exact") is False:
                            result["blockers"].append("native_read_selection_boundary_ambiguous")
                    except (ValueError,TypeError,KeyError,PermissionError,sqlite3.Error,OverflowError,RecursionError,RuntimeError):
                        result["blockers"].append("native_impact_target_or_read_held")
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,RuntimeError):
            revision=None
            for key in matched_grants:
                results[key]["native_footprint"]=None
                results[key]["native_footprint_available"]=False
                results[key].pop("isolated_transaction_rollback",None)
                results[key].pop("isolated_committed_compensation",None)
                results[key]["blockers"].append("native_impact_snapshot_unavailable_or_changed")
    if review_deadline is not None and time.monotonic()>=review_deadline:
        raise PermissionError("impact_preview_time_budget_exhausted")
    finished=datetime.now(timezone.utc)
    if finished<now or finished>=expiry(review["expires_at"]) or policy()!=grants:
        raise PermissionError("impact_preview_grant_or_clock_changed")
    for key,result in results.items():
        if result["grant_sha256"] is not None and match(grants,cycle,rev,review,steps[key],finished) is None:
            raise PermissionError("impact_preview_grant_expired")
    variants=[]
    for variant in static["variants"]:
        selected=[results[k] for k in variant["step_ids"]]
        available=bool(selected) and all(r["native_footprint_available"] for r in selected)
        writes=[r for r in selected if r["native_footprint"] and r["native_footprint"]["effect"]=="potential_mutation"]
        # Never add per-step snapshots as though they were a sequential dry run.
        # Even a read after a hypothetical write could return different rows.
        composition_required=bool(writes and len(selected)>1)
        blockers={reason for r in selected for reason in r["blockers"]}
        if composition_required: blockers.add("sequential_effect_composition_unverified")
        variants.append({"kind":variant["kind"],"step_ids":variant["step_ids"],"all_step_footprints_available":available,
            "sequential_effect_composition_required":composition_required,
            "expected_distinct_entity_write_count":len(writes) if available and not composition_required else None,
            "reported_estimate":variant["reported_estimate"],"reported_resource_envelope":variant["reported_resource_envelope"],
            "candidate_blockers":variant["blockers"],"blockers":sorted(blockers),"actual_impact_verified":False,"review_hold":True})
    material={"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],
        "review_receipt_sha256":review["receipt_sha256"],"candidate_preview_sha256":static["preview_sha256"],"impact_policy_sha256":digest(grants),
        "world_revision":revision,"checked_at":now.isoformat(),"finished_at":finished.isoformat(),
        "steps":list(results.values()),"variants":variants,"preview_only":True,
        "mutation_performed":False,"dispatch_performed":False,"actual_effect_verified":False,
        "cross_store_atomic":False,"execution_allowed":False,"grants_authority":False,
        "project_isolation_verified":False,"review_hold":True}
    return {**material,"live_impact_sha256":digest(material)}


def recheck_return(receipt,now,*,engine=None,cycle=None,review=None,review_deadline=None):
    """Recheck the preview policy after the outer source revalidation."""
    if (receipt.get("live_impact_sha256")!=digest({k:v for k,v in receipt.items() if k!="live_impact_sha256"})
        or receipt.get("execution_allowed") is not False or receipt.get("grants_authority") is not False):
        raise ValueError("impact_preview_receipt_changed")
    if review_deadline is not None and time.monotonic()>=review_deadline:
        raise PermissionError("impact_preview_return_time_budget_exhausted")
    grants=policy()
    if digest(grants)!=receipt["impact_policy_sha256"] or now<expiry(receipt["finished_at"]):
        raise PermissionError("impact_preview_policy_or_clock_changed")
    current={digest(g) for g in grants if now<expiry(g["expires_at"])}
    if any(r["grant_sha256"] is not None and r["grant_sha256"] not in current for r in receipt["steps"]):
        raise PermissionError("impact_preview_grant_expired")

    if engine is None:
        return
    if cycle is None or review is None:
        raise ValueError("impact_preview_return_binding_missing")
    rev=verify_cycle_plan_revision(cycle)
    if (receipt["cycle_id"]!=cycle["cycle_id"] or receipt["revision_sha256"]!=rev["revision_sha256"]
        or receipt["review_receipt_sha256"]!=review["receipt_sha256"]):
        raise PermissionError("impact_preview_return_binding_changed")
    graph=cycle["evidence"]["plan_graph"]
    if ([r["step_id"] for r in receipt["steps"]]!=graph["order"]
        or len(receipt["steps"])>32):
        raise ValueError("impact_preview_return_step_inventory_changed")
    available=[r for r in receipt["steps"] if r["native_footprint_available"]]
    if not available:
        finished=datetime.now(timezone.utc)
        if finished<now or finished>=expiry(review["expires_at"]) or policy()!=grants:
            raise PermissionError("impact_preview_return_grant_or_clock_changed")
        if review_deadline is not None and time.monotonic()>=review_deadline:
            raise PermissionError("impact_preview_return_time_budget_exhausted")
        return
    steps={s["id"]:s for s in graph["steps"]}
    targets=parse_targets(cycle["observations"],graph)
    target_map=targets["steps"] if targets else {}
    with snapshot(engine,min(time.monotonic()+MAX_SECONDS,review_deadline) if review_deadline is not None else time.monotonic()+MAX_SECONDS) as (con,revision,world):
        if revision!=receipt["world_revision"]:
            raise ValueError("impact_preview_return_world_changed")
        for r in available:
            step=steps[r["step_id"]]
            grant=match(grants,cycle,rev,review,step,now)
            if grant is None or digest(grant)!=r["grant_sha256"]:
                raise PermissionError("impact_preview_return_grant_changed")
            inputs=grant["inputs"]
            fresh=native_footprint(con,revision,world,step,inputs,cycle["goal"],target_map.get(step["id"],[]))
            if canonical(fresh)!=canonical(r["native_footprint"]):
                raise ValueError("impact_preview_return_affected_set_changed")
    finished=datetime.now(timezone.utc)
    if finished<now or finished>=expiry(review["expires_at"]) or policy()!=grants:
        raise PermissionError("impact_preview_return_grant_or_clock_changed")
    if review_deadline is not None and time.monotonic()>=review_deadline:
        raise PermissionError("impact_preview_return_time_budget_exhausted")
    if any(match(grants,cycle,rev,review,steps[r["step_id"]],finished) is None for r in available):
        raise PermissionError("impact_preview_return_grant_expired")
