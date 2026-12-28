"""PR37-160: fenced local review leases, not native worker authority."""
from services.fabric.msc_autonomy_atomic import atomic
import json
import secrets
import hmac
from datetime import timedelta
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_task_fairness as fairness
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,ID,HEX,unique
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-REVIEW-LEASE-1.0"
MAX_SECONDS=30
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_review_leases(
    task_id TEXT PRIMARY KEY REFERENCES cognitive_autonomy_tasks(task_id),
    generation INTEGER NOT NULL CHECK(generation BETWEEN 1 AND 64),
    receipt_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_review_lease_history(
    task_id TEXT NOT NULL REFERENCES cognitive_autonomy_tasks(task_id),
    generation INTEGER NOT NULL CHECK(generation BETWEEN 1 AND 64),
    receipt_json TEXT NOT NULL,
    PRIMARY KEY(task_id,generation));"""

def load(con,tid):
    row=con.execute("SELECT generation,receipt_json FROM cognitive_autonomy_review_leases WHERE task_id=?",(tid,)).fetchone()
    if row is None:
        if con.execute("SELECT 1 FROM cognitive_autonomy_review_lease_history WHERE task_id=? LIMIT 1",(tid,)).fetchone():
            raise ValueError("autonomy_lease_head_missing")
        return None
    generation,raw=row
    # The mutable head is not independent evidence of its own authority.
    history=con.execute("""SELECT generation,length(receipt_json) FROM cognitive_autonomy_review_lease_history
        WHERE task_id=? ORDER BY generation LIMIT ?""",(tid,tasks.MAX_EVENTS+1)).fetchall()
    r=_verify(con,tid,generation,raw)
    original=con.execute("""SELECT receipt_json FROM cognitive_autonomy_review_lease_history
        WHERE task_id=? AND generation=? AND length(receipt_json)<=65536""",(tid,generation)).fetchone()
    if ([g for g,_ in history]!=list(range(1,generation+1))
        or any(not 1<=size<=65536 for _,size in history)
        or original is None or original[0]!=json.dumps(r,sort_keys=True)):
        raise ValueError("autonomy_lease_history_binding_invalid")
    return r

def historical(con,tid,generation):
    latest=load(con,tid)
    if latest is None or type(generation) is not int or not 1<=generation<=latest["generation"]:
        raise ValueError("autonomy_lease_historical_generation_invalid")
    raw=con.execute("""SELECT receipt_json FROM cognitive_autonomy_review_lease_history
        WHERE task_id=? AND generation=?""",(tid,generation)).fetchone()
    if raw is None:
        raise ValueError("autonomy_lease_history_missing")
    return _verify(con,tid,generation,raw[0])

def _verify(con,tid,generation,raw):
    if type(raw) is not str or len(raw)>65536:
        raise ValueError("autonomy_lease_receipt_limit")
    r=json.loads(raw,object_pairs_hook=unique)
    fields={"schema","task_id","generation","holder","token_sha256","task_revision","task_sha256","issued_at","expires_at","execution_allowed","grants_authority","lease_sha256"}
    if (type(r) is not dict or set(r) not in (fields,fields|{"resource_admission"}) or r.get("schema")!=SCHEMA or r.get("task_id")!=tid
        or r.get("generation")!=generation or r.get("lease_sha256")!=digest({k:v for k,v in r.items() if k!="lease_sha256"})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False):
        raise ValueError("autonomy_lease_receipt_invalid")
    issued=expiry(r["issued_at"]);until=expiry(r["expires_at"])
    if (type(r["generation"]) is not int or not 1<=generation<=tasks.MAX_EVENTS
        or type(r.get("holder")) is not str or not ID.fullmatch(r["holder"])
        or any(type(r.get(k)) is not str or not HEX.fullmatch(r[k]) for k in ("token_sha256","task_sha256"))
        or type(r.get("task_revision")) is not int or not 2<=r["task_revision"]<=tasks.MAX_EVENTS
        or not issued<until<=issued+timedelta(seconds=MAX_SECONDS)):
        raise ValueError("autonomy_lease_window_invalid")
    task=tasks.load(con,tid)
    event=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=?",(tid,r["task_revision"])).fetchone()
    if (event is None or r["task_revision"]>task["revision"] or until>expiry(task["expires_at"])
        or r["task_sha256"]!=tasks.at_revision(con,tid,r["task_revision"])["task_sha256"]):
        raise ValueError("autonomy_lease_task_binding_invalid")
    e=tasks.verify(event[0],"event_sha256")
    if e["to_state"]!="RESERVED" or expiry(e["changed_at"])!=issued:
        raise ValueError("autonomy_lease_reservation_binding_invalid")
    count=con.execute("""SELECT COUNT(*) FROM cognitive_autonomy_task_events WHERE task_id=? AND revision<=?
        AND json_extract(receipt_json,'$.to_state')='RESERVED'""",(tid,r["task_revision"])).fetchone()[0]
    if count!=generation:
        raise ValueError("autonomy_lease_generation_history_invalid")
    stored_config=con.execute("SELECT receipt_json FROM cognitive_autonomy_schedule_config WHERE revision=?",(task["config_revision"],)).fetchone()
    if stored_config is None:
        raise ValueError("autonomy_lease_historical_config_missing")
    original=scheduler.checked(stored_config[0],"config_sha256")
    if original["config_sha256"]!=task["config_sha256"]:
        raise ValueError("autonomy_lease_historical_config_changed")
    definition=[d for d in original["definitions"] if d["schedule_id"]==task["schedule_id"]]
    if len(definition)!=1:
        raise ValueError("autonomy_lease_historical_schedule_missing")
    from services.fabric import msc_autonomy_maintenance_windows as windows
    windows.require_continuous_lease(definition[0],issued,until)
    if "resource_admission" in r:
        from services.fabric import msc_autonomy_resource_admission as resources
        resources.require_pinned(r)
    return r

@atomic
def claim(con,tid,revision,task_sha,holder,seconds,now,*,environ=None,resource_sample=None):
    scheduler.tx(con);current=clock(now)
    if type(holder) is not str or not ID.fullmatch(holder) or type(seconds) is not int or not 1<=seconds<=MAX_SECONDS:
        raise ValueError("autonomy_lease_claim_invalid")
    task=tasks.load(con,tid)
    if not con.execute("SELECT 1 FROM cognitive_autonomy_review_leases WHERE task_id=?",(tid,)).fetchone() and con.execute(
        "SELECT 1 FROM cognitive_autonomy_review_lease_history WHERE task_id=? LIMIT 1",(tid,)).fetchone():
        raise PermissionError("autonomy_lease_history_missing")
    prior=load(con,tid)
    from services.fabric import msc_autonomy_pause as admission
    control=admission.load(con)
    from services.fabric import msc_autonomy_cancellation as cancellation
    cancellation.require_not_cancelled(con,task)
    if task["state"]!="QUEUED":
        raise PermissionError("autonomy_lease_task_not_queued")
    until=min(current+timedelta(seconds=seconds),expiry(task["expires_at"]))
    if until<=current:
        raise PermissionError("autonomy_lease_window_invalid")
    from services.fabric import msc_autonomy_maintenance_windows as windows
    schedule=scheduler.schedule_row(con,task["schedule_id"])
    if schedule is None:
        raise PermissionError("autonomy_lease_schedule_missing")
    until=windows.cap_lease(schedule[0]["definition"],current,until)
    # A deleted latest lease must not reset a generation or allow a stale
    # attempt identity to be reused. Unfenced historical reservations hold.
    if prior is None and con.execute("""SELECT 1 FROM cognitive_autonomy_task_events
        WHERE task_id=? AND json_extract(receipt_json,'$.to_state')='RESERVED' LIMIT 1""",(tid,)).fetchone():
        raise PermissionError("autonomy_lease_history_missing")
    generation=1 if prior is None else prior["generation"]+1
    if generation>tasks.MAX_EVENTS or (prior and current<expiry(prior["issued_at"])):
        raise PermissionError("autonomy_lease_generation_or_clock")
    from services.fabric import msc_autonomy_resource_admission as resources
    capacity=resources.require_capacity(con,current,sample=resource_sample)
    reserved=fairness.reserve(con,tid,revision,task_sha,current,environ=environ)
    token=secrets.token_hex(32)
    material={"schema":SCHEMA,"task_id":tid,"generation":generation,"holder":holder,
        "token_sha256":digest(token),"task_revision":reserved["revision"],"task_sha256":reserved["task_sha256"],
        "issued_at":scheduler.stamp(current),"expires_at":scheduler.stamp(until),
        "resource_admission":capacity,
        "execution_allowed":False,"grants_authority":False}
    receipt={**material,"lease_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_review_lease_history VALUES(?,?,?)",
        (tid,generation,json.dumps(receipt,sort_keys=True)))
    if prior is None:
        con.execute("INSERT INTO cognitive_autonomy_review_leases VALUES(?,?,?)",(tid,generation,json.dumps(receipt,sort_keys=True)))
    elif con.execute("UPDATE cognitive_autonomy_review_leases SET generation=?,receipt_json=? WHERE task_id=? AND generation=? AND receipt_json=?",
        (generation,json.dumps(receipt,sort_keys=True),tid,prior["generation"],json.dumps(prior,sort_keys=True))).rowcount!=1:
        raise PermissionError("autonomy_lease_claim_conflict")
    if load(con,tid)!=receipt or tasks.load(con,tid)!=reserved:
        raise ValueError("autonomy_lease_claim_readback")
    tasks.require_current(con,reserved,current,environ)
    from services.fabric import msc_autonomy_conflict_locks as conflicts
    conflicts.require_fenced(con,reserved)
    latest=scheduler.schedule_row(con,task["schedule_id"])
    if latest is None or latest[0]["schedule_sha256"]!=schedule[0]["schedule_sha256"]:
        raise PermissionError("autonomy_lease_schedule_changed")
    windows.require_continuous_lease(latest[0]["definition"],current,expiry(receipt["expires_at"]))
    if admission.load(con)!=control:
        raise PermissionError("autonomy_lease_admission_changed")
    return {"lease":receipt,"token":token,"task":reserved,"execution_allowed":False}

def current_lease(con,tid,generation,holder,token,now,*,environ=None,new_work=True):
    scheduler.tx(con);current=clock(now);r=load(con,tid);task=tasks.load(con,tid)
    if (r is None or type(generation) is not int or generation!=r["generation"] or holder!=r["holder"]
        or type(token) is not str or len(token)!=64 or not hmac.compare_digest(digest(token),r["token_sha256"])
        or not expiry(r["issued_at"])<=current<expiry(r["expires_at"])
        or task["state"]!="RESERVED" or (task["revision"],task["task_sha256"])!=(r["task_revision"],r["task_sha256"])):
        raise PermissionError("autonomy_lease_fence_denied")
    from services.fabric import msc_autonomy_cancellation as cancellation
    from services.fabric import msc_autonomy_conflict_locks as conflicts
    cancellation.require_not_cancelled(con,task)
    conflicts.require_fenced(con,task)
    tasks.require_current(con,task,current,environ,new_work=new_work)
    if new_work:
        from services.fabric import msc_autonomy_maintenance_windows as windows
        schedule=scheduler.schedule_row(con,task["schedule_id"])
        if schedule is None:
            raise PermissionError("autonomy_lease_schedule_missing")
        windows.require_continuous_lease(schedule[0]["definition"],expiry(r["issued_at"]),expiry(r["expires_at"]))
    return task

def release(con,tid,generation,holder,token,now,*,environ=None):
    task=current_lease(con,tid,generation,holder,token,now,environ=environ,new_work=False)
    return tasks.transition(con,tid,task["revision"],task["task_sha256"],"QUEUED","reservation_released",now,environ=environ)

def recover(con,tid,revision,task_sha,now,*,environ=None):
    """Explicit recovery only. Old unfenced reservations are held, not replayed."""
    scheduler.tx(con);current=clock(now);task=tasks.load(con,tid);r=load(con,tid)
    if type(revision) is not int or task["state"]!="RESERVED" or (task["revision"],task["task_sha256"])!=(revision,task_sha):
        raise PermissionError("autonomy_lease_recovery_stale")
    bound=r is not None and (r["task_revision"],r["task_sha256"])==(revision,task_sha)
    if bound:
        from services.fabric import msc_autonomy_attempts as attempts
        if attempts.pending(con,tid,r["generation"]) is not None:
            raise PermissionError("autonomy_lease_attempt_recovery_required")
    if bound and current<expiry(r["expires_at"]):
        raise PermissionError("autonomy_lease_still_active")
    if current>=expiry(task["expires_at"]):
        target,reason="EXPIRED","schedule_window_expired"
    else:
        target,reason="HELD","review_hold"
    return tasks.transition(con,tid,revision,task_sha,target,reason,current,environ=environ)
