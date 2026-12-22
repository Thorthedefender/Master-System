"""PR37-121: bounded retained-world target inventory; no actual effect certification."""
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_context_relevance import scope_allowed,overlap

SCHEMA="MSC-DECISION-SCOPE-1.0"
FIELD="plan_targets"
MAX_TARGETS=10
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}\Z")

def parse(observations,graph):
    if FIELD not in observations:
        return {}
    raw=observations[FIELD]
    if not graph["declared"] or type(raw) is not dict or set(raw)!={"schema","maximum_records","steps"} or raw["schema"]!=SCHEMA:
        raise ValueError("invalid_plan_targets")
    cap,rows=raw["maximum_records"],raw["steps"]
    if type(cap) is not int or not 1<=cap<=MAX_TARGETS or type(rows) is not list or not 1<=len(rows)<=32:
        raise ValueError("invalid_plan_target_budget")
    valid={s["id"] for s in graph["steps"]}
    result={}
    for row in rows:
        if type(row) is not dict or set(row)!={"step_id","entity_ids"}:
            raise ValueError("invalid_plan_target_step")
        key,ids=row["step_id"],row["entity_ids"]
        if (type(key) is not str or key not in valid or key in result or type(ids) is not list
            or not 1<=len(ids)<=MAX_TARGETS or any(type(i) is not str or not ID.fullmatch(i) for i in ids)
            or len(set(ids))!=len(ids)):
            raise ValueError("invalid_plan_target_step")
        result[key]=sorted(ids)
    return {"maximum_records":cap,"steps":result}

def inventory(goal,world):
    records=world["relevant_entities"]
    if type(records) is not list or len(records)>MAX_TARGETS:
        raise ValueError("plan_target_inventory_budget")
    seen=set()
    result={}
    for row in records:
        key=row["entity_id"]
        if type(key) is not str or not 1<=len(key)<=256 or key in seen:
            raise ValueError("invalid_plan_target_inventory")
        seen.add(key)
        if (scope_allowed(row) and overlap(goal,row)
            and row.get("freshness",{}).get("current_evidence_eligible") is True
            and row.get("temporal",{}).get("current_context_eligible") is not False):
            result[key]=digest({k:v for k,v in row.items() if k not in ("freshness","temporal")})
    return result

def assess(goal,observations,constraints,scoped,world):
    graph=validate(goal,observations,constraints,scoped)
    contract=parse(observations,graph)
    records=inventory(goal,world) if graph["declared"] else {}
    snapshot=world.get("snapshot")
    revision=snapshot.get("revision") if type(snapshot) is dict else None
    stable=type(revision) is int and revision>=0
    rows=[]
    requested=set()
    missing_steps=[]
    for key in graph["order"]:
        ids=contract["steps"].get(key,[]) if contract else []
        requested.update(ids)
        if not ids:
            missing_steps.append(key)
        matched=[i for i in ids if i in records and scoped is True and stable]
        rows.append({"step_id":key,"requested_count":len(ids) if ids else None,
            "matched_retained_count":len(matched),"matched_record_digests":[digest([i,records[i]]) for i in matched],
            "missing_or_unadmitted_count":len(ids)-len(matched),
            "actual_affected_record_count":None,"effect_verified":False,"review_hold":True})
    blockers=[]
    if graph["declared"]:
        blockers.extend(("native_effect_adapter_missing","actual_affected_set_unverified"))
        if not contract or missing_steps: blockers.append("unbounded_or_missing_step_targets")
        if contract and len(requested)>contract["maximum_records"]: blockers.append("declared_record_cap_exceeded")
        if not stable: blockers.append("native_snapshot_revision_missing")
        summary=world.get("summary") or {}
        if type(summary.get("entities")) is int and summary["entities"]>MAX_TARGETS:
            blockers.append("native_target_inventory_window_incomplete")
        if scoped is not True: blockers.append("scope_not_admitted")
        if any(r["missing_or_unadmitted_count"] for r in rows): blockers.append("requested_records_not_retained_or_admitted")
    result={"schema":SCHEMA,"declared":graph["declared"],"graph_sha256":graph.get("graph_sha256"),
        "world_revision":revision if stable else None,"retained_inventory_sha256":digest(records),
        "retained_view_sha256":digest(world.get("relevant_entities",[])),
        "retained_view_count":len(world.get("relevant_entities",[])),
        "world_snapshot_sha256":digest(snapshot),
        "requested_distinct_count":len(requested) if contract else None,"maximum_records":contract["maximum_records"] if contract else None,
        "steps":rows,"blockers":sorted(blockers),"review_hold":bool(blockers),
        "complete_inventory_verified":False,"actual_effect_verified":False,"project_isolation_verified":False,
        "execution_allowed":False,"grants_authority":False}
    return {**result,"scope_preview_sha256":digest(result)}

def verify_cycle_scope(cycle):
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],cycle["world_context"])
    if canonical(expected)!=canonical(cycle["evidence"]["decision_scope"]):
        raise ValueError("decision_scope_receipt_mismatch")
    return expected

def _stable_view(rows):
    # Age is a sampled elapsed duration. Keep all actual evidence, temporal
    # metadata, TTL, freshness classification and eligibility in the comparison.
    return [{**row,"freshness":{k:v for k,v in row["freshness"].items() if k!="age_seconds"}}
            if type(row.get("freshness")) is dict else row for row in rows]

def recheck_snapshot(receipt,current_world,goal,*,retained_view=None):
    current_view=current_world.get("relevant_entities",[])
    if type(current_view) is not list or len(current_view)>10 or any(type(r) is not dict or type(r.get("entity_id")) is not str for r in current_view) or len({r["entity_id"] for r in current_view})!=len(current_view):
        raise ValueError("decision_scope_live_inventory_invalid")
    view_matches=digest(current_view)==receipt["retained_view_sha256"]
    if retained_view is not None:
        view_matches=(digest(retained_view)==receipt["retained_view_sha256"]
            and digest(_stable_view(retained_view))==digest(_stable_view(current_view)))
    snap=current_world.get("snapshot")
    if (receipt["world_revision"] is None or type(snap) is not dict
        or snap.get("revision")!=receipt["world_revision"]
        or digest(inventory(goal,current_world))!=receipt["retained_inventory_sha256"]
        or not view_matches
        or len(current_world.get("relevant_entities",[]))!=receipt["retained_view_count"]
        or digest(snap)!=receipt["world_snapshot_sha256"]):
        raise ValueError("decision_scope_snapshot_changed")
    return {"snapshot_matched":True,"actual_effect_verified":False,"execution_allowed":False}

def native_target_recheck(engine,cycle,receipt,current_world):
    """Re-read only already admitted declared target IDs; never scan private IDs."""
    from services.fabric.msc_world_model import WorldModelStore
    if not isinstance(getattr(engine,"world",None),WorldModelStore):
        return {"native_target_rows_rechecked":False,"matched_native_target_count":None,"native_target_inventory_sha256":None}
    from services.fabric.msc_live_plan_impact import snapshot,MAX_ROW_BYTES
    import time
    graph=validate(cycle["goal"],cycle["observations"],cycle["constraints"],cycle["context_manifest"]["scope_admission_checked"])
    contract=parse(cycle["observations"],graph)
    admitted=inventory(cycle["goal"],current_world)
    requested={i for ids in contract["steps"].values() for i in ids} if contract else set()
    if not contract or len(requested)>contract["maximum_records"] or cycle["context_manifest"]["scope_admission_checked"] is not True:
        return {"native_target_rows_rechecked":False,"matched_native_target_count":None,"native_target_inventory_sha256":None}
    verified={}
    with snapshot(engine,time.monotonic()+.5) as (con,revision,world):
        if revision!=receipt["world_revision"]:
            raise ValueError("decision_scope_native_revision_changed")
        for key in sorted(requested & admitted.keys()):
            size=con.execute("SELECT length(CAST(state_json AS BLOB)) FROM world_entities WHERE entity_id=?",(key,)).fetchone()
            if size is None or type(size[0]) is not int or size[0]>MAX_ROW_BYTES:
                raise ValueError("decision_scope_native_target_unavailable")
            row=world._entity(con.execute("SELECT * FROM world_entities WHERE entity_id=?",(key,)).fetchone())
            if not scope_allowed(row) or not overlap(cycle["goal"],row) or digest(row)!=admitted[key]:
                raise ValueError("decision_scope_native_target_changed")
            verified[key]=digest(row)
    return {"native_target_rows_rechecked":True,"matched_native_target_count":len(verified),
            "native_target_inventory_sha256":digest(verified),"all_declared_targets_matched":len(verified)==len(requested)}

def recheck_live(engine,cycle):
    """Read a fresh bounded native view; reject sample drift, never certify full scope."""
    receipt=verify_cycle_scope(cycle)
    if not hasattr(engine,"_world_context") or getattr(engine,"world",None) is None:
        raise ValueError("decision_scope_live_world_unavailable")
    new=engine._world_context(cycle["goal"],cycle["observations"])
    checked=recheck_snapshot(receipt,new,cycle["goal"],retained_view=cycle["world_context"]["relevant_entities"])
    native=native_target_recheck(engine,cycle,receipt,new)
    latest=engine._world_context(cycle["goal"],cycle["observations"])
    recheck_snapshot(receipt,latest,cycle["goal"],retained_view=cycle["world_context"]["relevant_entities"])
    if native_target_recheck(engine,cycle,receipt,latest)!=native or verify_cycle_scope(cycle)!=receipt:
        raise ValueError("decision_scope_native_target_inventory_changed")
    return {**checked,**native,"live_sample_rechecked":True,
        "complete_world_inventory_verified":False,"external_target_scan_performed":False,
        "execution_allowed":False,"grants_authority":False}
