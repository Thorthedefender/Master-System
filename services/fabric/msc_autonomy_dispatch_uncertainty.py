"""PR37-161: durable uncertainty quarantine for the local review lane.

A report is not proof that an external send occurred. No dispatch, retry,
clearance or completion authority is implemented.
"""
from services.fabric.msc_autonomy_atomic import atomic
import json
import hmac
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_review_leases as leases
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,HEX
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-DISPATCH-UNCERTAINTY-1.0"
REASONS=frozenset({"transport_timeout","connection_lost","process_interrupted","acknowledgment_missing"})

def load(con,tid):
    row=con.execute("SELECT schedule_id,receipt_json FROM cognitive_autonomy_dispatch_holds WHERE task_id=?",(tid,)).fetchone()
    if row is None:
        return None
    sid,raw=row;r=json.loads(raw)
    if (type(r) is not dict or r.get("schema")!=SCHEMA or (r.get("task_id"),r.get("schedule_id"))!=(tid,sid)
        or r.get("receipt_sha256")!=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        or r.get("reason") not in REASONS or r.get("execution_allowed") is not False
        or r.get("grants_authority") is not False or r.get("external_effect_verified") is not False
        or r.get("retry_allowed") is not False or r.get("reconciliation_required") is not True):
        raise ValueError("autonomy_dispatch_hold_invalid")
    reported=expiry(r["reported_at"])
    task=tasks.load(con,tid);lease=leases.load(con,tid)
    if (r.get("phase")!="UNCERTAIN" or type(r.get("generation")) is not int or lease is None
        or (r["generation"],r["lease_sha256"])!=(lease["generation"],lease["lease_sha256"])
        or (sid,r.get("nomination_sha256"))!=(task["schedule_id"],task["nomination_sha256"])
        or any(type(r.get(k)) is not str or not HEX.fullmatch(r[k]) for k in ("observed_task_sha256","held_task_sha256"))
        or r.get("held_task_state") not in ("QUEUED","RESERVED","HELD","CANCELLED","EXPIRED")
        or reported<expiry(lease["issued_at"])):
        raise ValueError("autonomy_dispatch_hold_binding_invalid")
    if reported!=expiry(task["changed_at"]) and r["held_task_state"]=="HELD" and r["held_task_sha256"]==task["task_sha256"] and task["reason"]=="dispatch_uncertain":
        raise ValueError("autonomy_dispatch_hold_clock_binding")
    if r["held_task_sha256"]==task["task_sha256"] and r["held_task_state"]!=task["state"]:
        raise ValueError("autonomy_dispatch_hold_state_invalid")
    # Bind both historical task hashes to the actual retained event chain.
    # Legacy receipts lack revision pins; bounded reconstruction is required.
    if "observed_task_revision" in r or "held_task_revision" in r:
        observed=tasks.at_revision(con,tid,r["observed_task_revision"])
        held=tasks.at_revision(con,tid,r["held_task_revision"])
    else:
        historical=[tasks.at_revision(con,tid,i) for i in range(lease["task_revision"],task["revision"]+1)]
        observed=next((p for p in historical if p["task_sha256"]==r["observed_task_sha256"]),None)
        held=next((p for p in historical if p["task_sha256"]==r["held_task_sha256"]),None)
    if (observed is None or held is None or observed["task_sha256"]!=r["observed_task_sha256"]
        or held["task_sha256"]!=r["held_task_sha256"] or held["state"]!=r["held_task_state"]
        or observed["revision"]<lease["task_revision"] or held["revision"] not in (observed["revision"],observed["revision"]+1)
        or reported<expiry(observed["changed_at"])
        or (held["revision"]!=observed["revision"] and (held["state"]!="HELD" or held["reason"]!="dispatch_uncertain"
            or expiry(held["changed_at"])!=reported))):
        raise ValueError("autonomy_dispatch_hold_historical_binding_invalid")
    return r

def authenticate(con,tid,generation,holder,token):
    """Evidence intake permits an expired latest lease; it grants no work."""
    lease=leases.load(con,tid)
    if (lease is None or type(generation) is not int or generation!=lease["generation"]
        or holder!=lease["holder"] or type(token) is not str or len(token)!=64
        or not hmac.compare_digest(digest(token),lease["token_sha256"])):
        raise PermissionError("autonomy_dispatch_report_lease_denied")
    return lease

@atomic
def record_bound(con,task,lease,reason,now):
    """Trusted internal intake only; caller must authenticate or recover a stored attempt."""
    scheduler.tx(con);current=clock(now)
    if type(reason) is not str or reason not in REASONS:
        raise ValueError("autonomy_dispatch_reason_invalid")
    tid=task["task_id"];prior=load(con,tid)
    if prior:
        if tasks.load(con,tid)!=task or leases.load(con,tid)!=lease:
            raise PermissionError("autonomy_dispatch_report_stale")
        if current<expiry(prior["reported_at"]):
            raise PermissionError("autonomy_dispatch_report_clock_regressed")
        if (prior["lease_sha256"],prior["reason"])!=(lease["lease_sha256"],reason):
            raise PermissionError("autonomy_dispatch_report_conflict")
        return prior
    if tasks.load(con,tid)!=task or leases.load(con,tid)!=lease or lease["task_id"]!=tid:
        raise PermissionError("autonomy_dispatch_report_stale")
    if current<max(expiry(lease["issued_at"]),expiry(task["changed_at"])):
        raise PermissionError("autonomy_dispatch_report_clock_regressed")
    if task["revision"]<lease["task_revision"]:
        raise PermissionError("autonomy_dispatch_report_task_binding")
    row=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=?",(tid,lease["task_revision"])).fetchone()
    if row is None or tasks.verify(row[0],"event_sha256")["to_state"]!="RESERVED":
        raise ValueError("autonomy_dispatch_report_reservation_missing")
    # A late protective report must not predate its retained attempt.
    from services.fabric import msc_autonomy_attempts as attempts
    aid=attempts.identity(tid,lease["generation"])
    origin=con.execute("SELECT receipt_json FROM cognitive_autonomy_attempts WHERE attempt_id=?",(aid,)).fetchone()
    if origin is not None:
        start=attempts.verify(origin[0])
        if start["lease_sha256"]!=lease["lease_sha256"] or expiry(start["recorded_at"])>current:
            raise ValueError("autonomy_dispatch_attempt_origin_changed")
    result=task
    if task["state"] in ("QUEUED","RESERVED") and task["revision"]<tasks.MAX_EVENTS-1:
        result=tasks.transition(con,tid,task["revision"],task["task_sha256"],"HELD","dispatch_uncertain",current)
    material={"schema":SCHEMA,"task_id":tid,"schedule_id":task["schedule_id"],
        "nomination_sha256":task["nomination_sha256"],"generation":lease["generation"],
        "lease_sha256":lease["lease_sha256"],"observed_task_sha256":task["task_sha256"],
        "held_task_sha256":result["task_sha256"],"held_task_state":result["state"],
        "observed_task_revision":task["revision"],"held_task_revision":result["revision"],
        "reason":reason,"phase":"UNCERTAIN","reported_at":scheduler.stamp(current),
        "external_effect_verified":False,"reconciliation_required":True,
        "retry_allowed":False,"execution_allowed":False,"grants_authority":False}
    receipt={**material,"receipt_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_dispatch_holds VALUES(?,?,?)",(tid,task["schedule_id"],json.dumps(receipt,sort_keys=True)))
    saved_origin=con.execute("SELECT receipt_json FROM cognitive_autonomy_attempts WHERE attempt_id=?",(aid,)).fetchone()
    if saved_origin!=origin or load(con,tid)!=receipt or tasks.load(con,tid)!=result or leases.load(con,tid)!=lease:
        raise ValueError("autonomy_dispatch_hold_readback")
    return receipt

def report(con,tid,generation,holder,token,reason,now):
    scheduler.tx(con)
    lease=authenticate(con,tid,generation,holder,token)
    return record_bound(con,tasks.load(con,tid),lease,reason,now)

def inventory(con,*,after="",limit=8):
    scheduler.tx(con)
    if type(after) is not str or (after and (len(after)!=64 or any(c not in "0123456789abcdef" for c in after))) or type(limit) is not int or not 1<=limit<=32:
        raise ValueError("autonomy_dispatch_inventory_invalid")
    ids=con.execute("SELECT task_id FROM cognitive_autonomy_dispatch_holds WHERE task_id>? ORDER BY task_id LIMIT ?",(after,limit+1)).fetchall()
    rows=[load(con,tid) for (tid,) in ids[:limit]]
    return {"holds":rows,"next_after":rows[-1]["task_id"] if len(ids)>limit else None,
            "retry_allowed":False,"execution_allowed":False,"grants_authority":False}
