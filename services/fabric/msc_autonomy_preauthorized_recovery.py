"""PR37-183: narrowly preauthorized local reservation recovery.

Only an expired, never-started reservation may be placed in HELD. No
external calls, process restarts, filesystem changes or automatic requeue.
"""
from services.fabric.msc_autonomy_atomic import atomic
import hashlib
import hmac
import json
import os
from datetime import timedelta
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_review_leases as leases
from services.fabric import msc_autonomy_attempts as attempts
from services.fabric import msc_autonomy_conflict_locks as conflicts
from services.fabric import msc_autonomy_pause as pause
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock,status
from services.fabric.msc_plan_approval import expiry,unique,ID,HEX
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-LOCAL-RECOVERY-1.0"
ENV="MSC_MASTER_AUTONOMY_RECOVERY_GRANTS"
ACTION="hold_expired_unstarted_reservation"
MAX_RECEIPTS=256
MAX_PER_HOUR=4
FIELDS={"grant_id","operator","token_sha256","action","task_id","preview_sha256","expires_at"}
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_recovery_receipts(
    grant_id TEXT PRIMARY KEY,task_id TEXT NOT NULL REFERENCES cognitive_autonomy_tasks(task_id),
    generation INTEGER NOT NULL,receipt_json TEXT NOT NULL,UNIQUE(task_id,generation));"""

def policy(environ=None):
    raw=(os.environ if environ is None else environ).get(ENV,"[]")
    try:
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>64:
            raise ValueError()
        ids=set();tokens=set()
        for r in rows:
            if type(r) is not dict or set(r)!=FIELDS or r["action"]!=ACTION:
                raise ValueError()
            if any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("grant_id","operator")):
                raise ValueError()
            if any(type(r[k]) is not str or not HEX.fullmatch(r[k]) for k in ("token_sha256","task_id","preview_sha256")):
                raise ValueError()
            if r["grant_id"] in ids or r["token_sha256"] in tokens:
                raise ValueError()
            expiry(r["expires_at"]);ids.add(r["grant_id"]);tokens.add(r["token_sha256"])
        return rows
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise PermissionError("autonomy_recovery_policy_invalid") from None

def preview(con,tid,now,*,environ=None):
    scheduler.tx(con);current=clock(now);pause.require_open(con)
    task=tasks.load(con,tid);lease=leases.load(con,tid)
    if (task["state"]!="RESERVED" or lease is None
        or (lease["task_revision"],lease["task_sha256"])!=(task["revision"],task["task_sha256"])
        or not expiry(lease["expires_at"])<=current<expiry(task["expires_at"])):
        raise PermissionError("autonomy_recovery_reservation_not_ready")
    tasks.require_current(con,task,current,environ,new_work=False)
    tasks.require_no_pending_attempt(con,task["schedule_id"])
    if attempts.load(con,attempts.identity(tid,lease["generation"])) is not None:
        raise PermissionError("autonomy_recovery_attempt_already_started")
    lock=conflicts.require_fenced(con,task)
    mode=status(con,environ=environ,now=current)
    material={"schema":SCHEMA,"action":ACTION,"task_id":tid,"task_revision":task["revision"],
        "task_sha256":task["task_sha256"],"event_sha256":task["last_event_sha256"],"generation":lease["generation"],
        "lease_sha256":lease["lease_sha256"],"lock_sha256":lock["lock_sha256"],"owner":task["owner"],
        "project":task["project"],"mode_sha256":mode["mode_sha256"],"control_sha256":pause.load(con)["control_sha256"],
        "expires_at":task["expires_at"],"target_state":"HELD","reversible_local_hold":True,
        "execution_allowed":False,"grants_authority":False}
    return {**material,"preview_sha256":digest(material)}

def load(con,grant_id):
    row=con.execute("SELECT task_id,generation,receipt_json FROM cognitive_autonomy_recovery_receipts WHERE grant_id=?",(grant_id,)).fetchone()
    if row is None:
        return None
    tid,generation,raw=row
    if len(raw)>65536:
        raise ValueError("autonomy_recovery_receipt_limit")
    r=json.loads(raw,object_pairs_hook=unique);task=tasks.load(con,tid)
    if (type(r) is not dict or set(r)!={"schema","grant_id","grant_sha256","operator","task_id","generation","action","preview_sha256","project","owner","prior_revision","prior_task_sha256","prior_event_sha256","lease_sha256","lock_sha256","result_revision","result_task_sha256","result_event_sha256","recorded_at","local_hold_verified","execution_allowed","grants_authority","external_effect_verified","automatic_requeue","receipt_sha256"} or r.get("schema")!=SCHEMA or r.get("grant_id")!=grant_id
        or type(r.get("operator")) is not str or not ID.fullmatch(r["operator"])
        or any(type(r.get(k)) is not str or not HEX.fullmatch(r[k]) for k in ("grant_sha256","preview_sha256","lease_sha256","lock_sha256"))
        or (r.get("task_id"),r.get("generation"))!=(tid,generation) or r.get("action")!=ACTION
        or r.get("receipt_sha256")!=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        or any(r.get(k) is not False for k in ("execution_allowed","grants_authority","external_effect_verified","automatic_requeue"))
        or type(r.get("generation")) is not int or not 1<=generation<=tasks.MAX_EVENTS
        or type(r.get("prior_revision")) is not int or r["prior_revision"]<2
        or type(r.get("result_revision")) is not int or r["result_revision"]!=r["prior_revision"]+1
        or r["result_revision"]>task["revision"]):
        raise ValueError("autonomy_recovery_receipt_invalid")
    for rev,key,state in ((r["prior_revision"],"prior_event_sha256","RESERVED"),(r["result_revision"],"result_event_sha256","HELD")):
        event=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=?",(tid,rev)).fetchone()
        if event is None:
            raise ValueError("autonomy_recovery_event_missing")
        e=tasks.verify(event[0],"event_sha256")
        if e["event_sha256"]!=r[key] or e["to_state"]!=state:
            raise ValueError("autonomy_recovery_event_changed")
        if state=="HELD" and (e["reason"]!="preauthorized_recovery_hold" or e.get("recovery_grant_sha256")!=r["grant_sha256"] or e["previous_event_sha256"]!=r["prior_event_sha256"] or e["changed_at"]!=r["recorded_at"]):
            raise ValueError("autonomy_recovery_postcondition_invalid")
    if (tasks.at_revision(con,tid,r["prior_revision"])["task_sha256"]!=r["prior_task_sha256"]
        or tasks.at_revision(con,tid,r["result_revision"])["task_sha256"]!=r["result_task_sha256"]):
        raise ValueError("autonomy_recovery_historical_task_pin_changed")
    if (task["project"],task["owner"])!=(r["project"],r["owner"]):
        raise ValueError("autonomy_recovery_scope_changed")
    lease=leases.load(con,tid)
    at=expiry(r["recorded_at"])
    count=con.execute("""SELECT COUNT(*) FROM cognitive_autonomy_task_events WHERE task_id=? AND revision<=?
        AND json_extract(receipt_json,'$.to_state')='RESERVED'""",(tid,r["prior_revision"])).fetchone()[0]
    if (count!=generation or lease is None or lease["generation"]<generation or at>=expiry(task["expires_at"])
        or (lease["generation"]==generation and ((lease["lease_sha256"],lease["task_revision"],lease["task_sha256"])!=
            (r["lease_sha256"],r["prior_revision"],r["prior_task_sha256"]) or expiry(lease["expires_at"])>at))
        or (lease["generation"]>generation and lease["task_revision"]<=r["result_revision"])):
        raise ValueError("autonomy_recovery_lease_binding_invalid")
    if attempts.load(con,attempts.identity(tid,generation)) is not None:
        raise ValueError("autonomy_recovery_unstarted_proof_changed")
    if task["revision"]==r["result_revision"] and (task["task_sha256"]!=r["result_task_sha256"] or conflicts.load(con,tid) is not None):
        raise ValueError("autonomy_recovery_postcondition_changed")
    if r.get("local_hold_verified") is not True:
        raise ValueError("autonomy_recovery_postcondition_invalid")
    expiry(r["recorded_at"])
    return r

def validate_budget_history(con):
    events=con.execute("""SELECT task_id,revision,receipt_json FROM cognitive_autonomy_task_events
        WHERE json_extract(receipt_json,'$.reason')='preauthorized_recovery_hold'
        ORDER BY task_id,revision LIMIT ?""",(MAX_RECEIPTS+1,)).fetchall()
    rows=con.execute("SELECT grant_id FROM cognitive_autonomy_recovery_receipts ORDER BY grant_id LIMIT ?",(MAX_RECEIPTS+1,)).fetchall()
    if len(events)!=len(rows) or len(rows)>MAX_RECEIPTS:
        raise ValueError("autonomy_recovery_budget_history_gap")
    expected=set()
    for tid,rev,raw in events:
        e=tasks.verify(raw,"event_sha256")
        expected.add((tid,rev,e["event_sha256"],e["recovery_grant_sha256"]))
    receipts=[load(con,gid) for (gid,) in rows]
    actual={(r["task_id"],r["result_revision"],r["result_event_sha256"],r["grant_sha256"]) for r in receipts}
    if actual!=expected:
        raise ValueError("autonomy_recovery_budget_history_mismatch")
    return receipts

@atomic
def apply(con,tid,action,pin,token,now,*,environ=None):
    scheduler.tx(con);current=clock(now);pause.require_open(con)
    control=pause.load(con);mode=status(con,environ=environ,now=current)
    if action!=ACTION or type(tid) is not str or not HEX.fullmatch(tid) or type(pin) is not str or not HEX.fullmatch(pin):
        raise PermissionError("autonomy_recovery_action_denied")
    if type(token) is not str or not 32<=len(token)<=512 or any(not 33<=ord(c)<=126 for c in token):
        raise PermissionError("autonomy_recovery_grant_required")
    hashed=hashlib.sha256(token.encode("ascii")).hexdigest()
    matches=[g for g in policy(environ) if hmac.compare_digest(g["token_sha256"],hashed)
        and (g["task_id"],g["action"],g["preview_sha256"])==(tid,action,pin) and current<expiry(g["expires_at"])]
    if len(matches)!=1:
        raise PermissionError("autonomy_recovery_grant_denied")
    g=matches[0];history=validate_budget_history(con);prior=load(con,g["grant_id"])
    if any(current<expiry(old["recorded_at"]) for old in history):
        raise PermissionError("autonomy_recovery_clock_regressed")
    if prior:
        if prior["grant_sha256"]!=digest(g) or current<expiry(prior["recorded_at"]):
            raise PermissionError("autonomy_recovery_grant_changed")
        if g not in policy(environ) or pause.load(con)!=control or status(con,environ=environ,now=current)!=mode or prior not in validate_budget_history(con):
            raise PermissionError("autonomy_recovery_replay_context_changed")
        return {"receipt":prior,"new_recovery":False,"execution_allowed":False}
    p=preview(con,tid,current,environ=environ)
    if p["preview_sha256"]!=pin:
        raise PermissionError("autonomy_recovery_preview_changed")
    if len(history)>=MAX_RECEIPTS:
        raise PermissionError("autonomy_recovery_budget_exhausted")
    recent=0
    for old in history:
        at=expiry(old["recorded_at"])
        if current<at:
            raise PermissionError("autonomy_recovery_clock_regressed")
        recent+=at>current-timedelta(hours=1)
    if recent>=MAX_PER_HOUR:
        raise PermissionError("autonomy_recovery_budget_exhausted")
    if con.execute("SELECT 1 FROM cognitive_autonomy_recovery_receipts WHERE task_id=? AND generation=?",(tid,p["generation"])).fetchone():
        raise PermissionError("autonomy_recovery_generation_consumed")
    result=tasks.transition(con,tid,p["task_revision"],p["task_sha256"],"HELD","preauthorized_recovery_hold",current,
        environ=environ,recovery_grant_sha256=digest(g))
    if result["state"]!="HELD" or conflicts.load(con,tid) is not None:
        raise ValueError("autonomy_recovery_postcondition_failed")
    material={"schema":SCHEMA,"grant_id":g["grant_id"],"grant_sha256":digest(g),"operator":g["operator"],
        "task_id":tid,"generation":p["generation"],"action":ACTION,"preview_sha256":pin,"project":p["project"],"owner":p["owner"],
        "prior_revision":p["task_revision"],"prior_task_sha256":p["task_sha256"],"prior_event_sha256":p["event_sha256"],
        "lease_sha256":p["lease_sha256"],"lock_sha256":p["lock_sha256"],"result_revision":result["revision"],
        "result_task_sha256":result["task_sha256"],"result_event_sha256":result["last_event_sha256"],
        "recorded_at":scheduler.stamp(current),"local_hold_verified":True,"execution_allowed":False,
        "grants_authority":False,"external_effect_verified":False,"automatic_requeue":False}
    r={**material,"receipt_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_recovery_receipts VALUES(?,?,?,?)",(g["grant_id"],tid,p["generation"],json.dumps(r,sort_keys=True)))
    if load(con,g["grant_id"])!=r or tasks.load(con,tid)!=result or conflicts.load(con,tid) is not None:
        raise ValueError("autonomy_recovery_persistence_invalid")
    pause.require_open(con)
    if g not in policy(environ) or pause.load(con)!=control or status(con,environ=environ,now=current)!=mode:
        raise PermissionError("autonomy_recovery_grant_changed_during_write")
    if sorted(validate_budget_history(con),key=lambda v:v["grant_id"])!=sorted([*history,r],key=lambda v:v["grant_id"]):
        raise ValueError("autonomy_recovery_budget_readback_missing")
    return {"receipt":r,"new_recovery":True,"execution_allowed":False}
