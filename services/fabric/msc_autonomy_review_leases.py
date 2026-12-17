"""PR37-160: fenced local review leases, not native worker authority."""
import json
import secrets
from datetime import timedelta
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_task_fairness as fairness
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,ID
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-REVIEW-LEASE-1.0"
MAX_SECONDS=30
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_review_leases(
    task_id TEXT PRIMARY KEY REFERENCES cognitive_autonomy_tasks(task_id),
    generation INTEGER NOT NULL CHECK(generation BETWEEN 1 AND 64),
    receipt_json TEXT NOT NULL);"""

def load(con,tid):
    row=con.execute("SELECT generation,receipt_json FROM cognitive_autonomy_review_leases WHERE task_id=?",(tid,)).fetchone()
    if row is None:
        return None
    generation,raw=row
    r=json.loads(raw)
    if (type(r) is not dict or r.get("schema")!=SCHEMA or r.get("task_id")!=tid
        or r.get("generation")!=generation or r.get("lease_sha256")!=digest({k:v for k,v in r.items() if k!="lease_sha256"})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False):
        raise ValueError("autonomy_lease_receipt_invalid")
    if not expiry(r["issued_at"])<expiry(r["expires_at"]):
        raise ValueError("autonomy_lease_window_invalid")
    return r

def claim(con,tid,revision,task_sha,holder,seconds,now,*,environ=None,resource_sample=None):
    scheduler.tx(con);current=clock(now)
    if type(holder) is not str or not ID.fullmatch(holder) or type(seconds) is not int or not 1<=seconds<=MAX_SECONDS:
        raise ValueError("autonomy_lease_claim_invalid")
    task=tasks.load(con,tid);prior=load(con,tid)
    from services.fabric import msc_autonomy_cancellation as cancellation
    cancellation.require_not_cancelled(con,task)
    if task["state"]!="QUEUED":
        raise PermissionError("autonomy_lease_task_not_queued")
    until=min(current+timedelta(seconds=seconds),expiry(task["expires_at"]))
    if until<=current:
        raise PermissionError("autonomy_lease_window_invalid")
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
    con.execute("INSERT INTO cognitive_autonomy_review_leases VALUES(?,?,?) ON CONFLICT(task_id) DO UPDATE SET generation=excluded.generation,receipt_json=excluded.receipt_json",
                (tid,generation,json.dumps(receipt,sort_keys=True)))
    return {"lease":receipt,"token":token,"task":reserved,"execution_allowed":False}

def current_lease(con,tid,generation,holder,token,now,*,environ=None,new_work=True):
    scheduler.tx(con);current=clock(now);r=load(con,tid);task=tasks.load(con,tid)
    if (r is None or type(generation) is not int or generation!=r["generation"] or holder!=r["holder"]
        or type(token) is not str or len(token)!=64 or digest(token)!=r["token_sha256"]
        or not expiry(r["issued_at"])<=current<expiry(r["expires_at"])
        or task["state"]!="RESERVED" or (task["revision"],task["task_sha256"])!=(r["task_revision"],r["task_sha256"])):
        raise PermissionError("autonomy_lease_fence_denied")
    tasks.require_current(con,task,current,environ,new_work=new_work)
    return task

def release(con,tid,generation,holder,token,now,*,environ=None):
    task=current_lease(con,tid,generation,holder,token,now,environ=environ,new_work=False)
    return tasks.transition(con,tid,task["revision"],task["task_sha256"],"QUEUED","reservation_released",now,environ=environ)

def recover(con,tid,revision,task_sha,now,*,environ=None):
    """Explicit recovery only. Old unfenced reservations are held, not replayed."""
    scheduler.tx(con);current=clock(now);task=tasks.load(con,tid);r=load(con,tid)
    if task["state"]!="RESERVED" or (task["revision"],task["task_sha256"])!=(revision,task_sha):
        raise PermissionError("autonomy_lease_recovery_stale")
    bound=r is not None and (r["task_revision"],r["task_sha256"])==(revision,task_sha)
    if bound and current<expiry(r["expires_at"]):
        raise PermissionError("autonomy_lease_still_active")
    if current>=expiry(task["expires_at"]):
        target,reason="EXPIRED","schedule_window_expired"
    else:
        target,reason="HELD","review_hold"
    return tasks.transition(con,tid,revision,task_sha,target,reason,current,environ=environ)
