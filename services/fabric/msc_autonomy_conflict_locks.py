"""PR37-173: local capability-target conflict locks, not external mutation authority."""
import json
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_allowlist import ACTIONS
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_approval import expiry
from services.fabric.msc_autonomy_modes import clock

SCHEMA="MSC-AUTONOMY-CONFLICT-LOCK-1.0"

def scope(task):
    # Server-defined capability target, never a caller-supplied path or URL.
    cap,_,_,_,_=ACTIONS[task["action"]]
    return {"project":task["project"],"capability":cap}

def key(task):
    return digest([SCHEMA,scope(task)])

def load(con,tid):
    row=con.execute("SELECT resource_key,receipt_json FROM cognitive_autonomy_conflict_locks WHERE task_id=?",(tid,)).fetchone()
    if row is None:
        return None
    resource,raw=row;r=json.loads(raw);task=tasks.load(con,tid)
    if (type(r) is not dict or r.get("schema")!=SCHEMA or r.get("task_id")!=tid
        or r.get("resource_key")!=resource or resource!=key(task) or r.get("scope")!=scope(task)
        or r.get("nomination_sha256")!=task["nomination_sha256"]
        or type(r.get("reservation_revision")) is not int or not 2<=r["reservation_revision"]<=task["revision"]
        or r.get("lock_sha256")!=digest({k:v for k,v in r.items() if k!="lock_sha256"})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False):
        raise ValueError("autonomy_conflict_lock_invalid")
    event=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=?",(tid,r["reservation_revision"])).fetchone()
    if event is None:
        raise ValueError("autonomy_conflict_lock_event_missing")
    e=tasks.verify(event[0],"event_sha256")
    historical=tasks.at_revision(con,tid,r["reservation_revision"])
    if e["to_state"]!="RESERVED" or e["event_sha256"]!=r["reservation_event_sha256"] or e["changed_at"]!=r["acquired_at"] or historical["task_sha256"]!=r.get("reservation_task_sha256"):
        raise ValueError("autonomy_conflict_lock_event_invalid")
    return r

def require_available(con,task):
    return _require_available(con,task)

def _require_available(con,task,*,exclude_task_id=None):
    scheduler.tx(con);resource=key(task)
    for table in ("cognitive_autonomy_conflict_locks","cognitive_autonomy_dispatch_holds"):
        if con.execute("SELECT 1 FROM "+table+" e LEFT JOIN cognitive_autonomy_tasks t ON e.task_id=t.task_id WHERE t.task_id IS NULL LIMIT 1").fetchone():
            raise ValueError("autonomy_conflict_orphan_evidence")
    locks=con.execute("SELECT task_id FROM cognitive_autonomy_conflict_locks LIMIT ?",(tasks.MAX_TASKS+1,)).fetchall()
    if len(locks)>tasks.MAX_TASKS:
        raise ValueError("autonomy_conflict_registry_limit")
    for (tid,) in locks:
        load(con,tid)
    row=con.execute("SELECT task_id FROM cognitive_autonomy_conflict_locks WHERE resource_key=?",(resource,)).fetchone()
    if row:
        load(con,row[0])
        raise PermissionError("autonomy_conflict_target_locked")
    # Legacy reservations and unresolved effects must not bypass the lock.
    rows=con.execute("""SELECT t.task_id FROM cognitive_autonomy_tasks t
        WHERE t.state='RESERVED' OR EXISTS(SELECT 1 FROM cognitive_autonomy_dispatch_holds h WHERE h.task_id=t.task_id)
        OR EXISTS(SELECT 1 FROM cognitive_autonomy_task_events e WHERE e.task_id=t.task_id AND json_extract(e.receipt_json,'$.reason')='dispatch_uncertain')
        OR EXISTS(SELECT 1 FROM cognitive_autonomy_attempts a LEFT JOIN cognitive_autonomy_attempt_acks k
                  ON a.attempt_id=k.attempt_id WHERE a.task_id=t.task_id AND k.attempt_id IS NULL)
        ORDER BY t.task_id LIMIT ?""",(tasks.MAX_TASKS+1,)).fetchall()
    if len(rows)>tasks.MAX_TASKS:
        raise ValueError("autonomy_conflict_registry_limit")
    for (tid,) in rows:
        if tid!=exclude_task_id and key(tasks.load(con,tid))==resource:
            raise PermissionError("autonomy_conflict_target_unresolved")

def acquire(con,reserved,now):
    scheduler.tx(con);current=clock(now)
    if reserved["state"]!="RESERVED" or tasks.load(con,reserved["task_id"])!=reserved:
        raise ValueError("autonomy_conflict_reservation_invalid")
    if expiry(reserved["changed_at"])!=current or reserved["revision"]<2:
        raise ValueError("autonomy_conflict_reservation_invalid")
    _require_available(con,reserved,exclude_task_id=reserved["task_id"])
    material={"schema":SCHEMA,"task_id":reserved["task_id"],"nomination_sha256":reserved["nomination_sha256"],
        "resource_key":key(reserved),"scope":scope(reserved),"reservation_revision":reserved["revision"],
        "reservation_task_sha256":reserved["task_sha256"],"reservation_event_sha256":reserved["last_event_sha256"],
        "acquired_at":scheduler.stamp(current),"execution_allowed":False,"grants_authority":False}
    r={**material,"lock_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_conflict_locks VALUES(?,?,?)",(r["task_id"],r["resource_key"],json.dumps(r,sort_keys=True)))
    if load(con,r["task_id"])!=r:
        raise ValueError("autonomy_conflict_lock_persistence_invalid")
    return r

def require_fenced(con,task):
    r=load(con,task["task_id"])
    if r is None or task["state"]!="RESERVED" or (r["reservation_revision"],r["reservation_task_sha256"])!=(task["revision"],task["task_sha256"]):
        raise PermissionError("autonomy_conflict_reservation_unfenced")
    return r

def settle(con,before,after,reason):
    scheduler.tx(con)
    if before["state"]!="RESERVED":
        return
    if (after["task_id"]!=before["task_id"] or after["revision"]!=before["revision"]+1
        or after["state"]=="RESERVED" or after["reason"]!=reason
        or tasks.load(con,after["task_id"])!=after
        or tasks.at_revision(con,before["task_id"],before["revision"])!=before):
        raise ValueError("autonomy_conflict_settlement_transition_invalid")
    r=load(con,before["task_id"])
    if r is None:
        return  # Legacy reservation; no new attempts permitted on it.
    if (r["reservation_revision"],r["reservation_task_sha256"])!=(before["revision"],before["task_sha256"]):
        raise ValueError("autonomy_conflict_settlement_stale")
    from services.fabric import msc_autonomy_dispatch_uncertainty as uncertainty
    from services.fabric import msc_autonomy_attempts as attempts
    if reason=="dispatch_uncertain" or uncertainty.load(con,before["task_id"]) is not None:
        return
    ids=con.execute("SELECT attempt_id FROM cognitive_autonomy_attempts WHERE task_id=? LIMIT ?",(before["task_id"],attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(ids)>attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_conflict_settlement_attempt_limit")
    pairs={}
    for (aid,) in ids:
        pair=attempts.load(con,aid)
        pairs[aid]=pair
        if pair is None or pair["start"]["task_id"]!=before["task_id"]:
            raise ValueError("autonomy_conflict_settlement_attempt_changed")
        if pair["ack"] is None or pair["ack"]["reason"] in ("dispatch_uncertain","lease_expired"):
            return
    if con.execute("DELETE FROM cognitive_autonomy_conflict_locks WHERE task_id=? AND resource_key=? AND receipt_json=?",
        (before["task_id"],r["resource_key"],json.dumps(r,sort_keys=True))).rowcount!=1 or load(con,before["task_id"]) is not None:
        raise ValueError("autonomy_conflict_lock_settlement_invalid")
    if tasks.load(con,after["task_id"])!=after or uncertainty.load(con,after["task_id"]) is not None or any(attempts.load(con,aid)!=p for aid,p in pairs.items()):
        raise ValueError("autonomy_conflict_lock_settlement_invalid")
