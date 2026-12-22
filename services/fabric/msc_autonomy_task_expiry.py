"""PR37-176: explicit bounded expiry settlement for local review work."""
from services.fabric.msc_autonomy_atomic import atomic
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric import msc_autonomy_attempts as attempts
from services.fabric import msc_autonomy_review_leases as leases
from services.fabric import msc_autonomy_dispatch_uncertainty as uncertainty
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,HEX

SCHEMA="MSC-AUTONOMY-TASK-EXPIRY-1.0"

def require_live(task,now):
    current=clock(now)
    if current<expiry(task["changed_at"]) or current<expiry(task["created_at"]):
        raise PermissionError("autonomy_task_clock_regressed")
    if current>=expiry(task["expires_at"]):
        raise PermissionError("autonomy_task_deadline_elapsed")
    if task["state"] in tasks.TERMINAL:
        raise PermissionError("autonomy_task_terminal")

@atomic
def settle(con,tid,revision,task_sha,now):
    """Expire the task without losing any unresolved effect evidence."""
    scheduler.tx(con);current=clock(now);task=tasks.load(con,tid)
    if type(revision) is not int or (task["revision"],task["task_sha256"])!=(revision,task_sha):
        raise PermissionError("autonomy_expiry_pin_changed")
    if current<expiry(task["changed_at"]) or current<expiry(task["expires_at"]):
        raise PermissionError("autonomy_expiry_not_due")
    if task["state"] in tasks.TERMINAL and task["state"]!="EXPIRED":
        raise PermissionError("autonomy_expiry_already_terminal")
    if task["state"]!="EXPIRED":
        task=tasks.transition(con,tid,revision,task_sha,"EXPIRED","schedule_window_expired",current)
    lease=leases.load(con,tid)
    if lease is not None:
        pending=attempts.pending(con,tid,lease["generation"])
        if pending is not None:
            # The original task is terminal before evidence intake. Recovery
            # cannot requeue it or claim an external effect did not happen.
            attempts.recover(con,tid,task["revision"],task["task_sha256"],current)
    hold=uncertainty.load(con,tid)
    from services.fabric import msc_autonomy_conflict_locks as conflicts
    lock=conflicts.load(con,tid)
    retained=[]
    for (raw,) in con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? ORDER BY revision",(tid,)):
        event=tasks.verify(raw,"event_sha256")
        if event["reason"]=="dispatch_uncertain":
            retained.append(event["event_sha256"])
    pending=[]
    rows=con.execute("SELECT attempt_id FROM cognitive_autonomy_attempts WHERE task_id=? ORDER BY generation LIMIT ?",(tid,attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(rows)>attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_expiry_attempt_limit")
    for (aid,) in rows:
        pair=attempts.load(con,aid)
        if current<expiry(pair["start"]["recorded_at"]) or (pair["ack"] and current<expiry(pair["ack"]["recorded_at"])):
            raise PermissionError("autonomy_expiry_clock_regressed")
        if pair["ack"] is None:
            pending.append(aid)
    if pending:
        # Any still-pending historical generation after settlement is not
        # recoverable under the latest token; hold rather than certify expiry.
        raise ValueError("autonomy_expiry_pending_generation_unresolved")
    if hold and current<expiry(hold["reported_at"]):
        raise PermissionError("autonomy_expiry_clock_regressed")
    if tasks.load(con,tid)!=task or (lock and current<expiry(lock["acquired_at"])):
        raise ValueError("autonomy_expiry_terminal_readback")
    return {"schema":SCHEMA,"task":task,"unresolved_attempt_ids":pending,
        "hold_sha256":hold["receipt_sha256"] if hold else None,
        "retained_uncertainty_event_sha256":retained,"retained_lock_sha256":lock["lock_sha256"] if lock else None,
        "reconciliation_required":bool(pending or hold or lock or retained),"deadline_elapsed":True,
        "reopen_allowed":False,"external_effect_verified":False,"execution_allowed":False,"grants_authority":False}

@atomic
def sweep(con,now,*,after="",limit=8):
    """Explicit bounded keyset scan; no scheduling, sleeps, or external calls."""
    scheduler.tx(con);current=clock(now)
    if type(after) is not str or (after and not HEX.fullmatch(after)) or type(limit) is not int or not 1<=limit<=32:
        raise ValueError("autonomy_expiry_page_invalid")
    if con.execute("SELECT COUNT(*) FROM (SELECT task_id FROM cognitive_autonomy_tasks LIMIT ?)",(tasks.MAX_TASKS+1,)).fetchone()[0]>tasks.MAX_TASKS:
        raise ValueError("autonomy_expiry_registry_limit")
    if con.execute("SELECT 1 FROM cognitive_autonomy_attempts a LEFT JOIN cognitive_autonomy_tasks t ON a.task_id=t.task_id WHERE t.task_id IS NULL LIMIT 1").fetchone():
        raise ValueError("autonomy_expiry_orphan_attempt")
    rows=con.execute("SELECT task_id FROM cognitive_autonomy_tasks WHERE task_id>? ORDER BY task_id LIMIT ?",(after,limit+1)).fetchall()
    out=[]
    for (tid,) in rows[:limit]:
        task=tasks.load(con,tid)
        if current<expiry(task["changed_at"]):
            raise PermissionError("autonomy_expiry_clock_regressed")
        unresolved_expired=task["state"]=="EXPIRED" and con.execute("""SELECT 1 FROM cognitive_autonomy_attempts a
            LEFT JOIN cognitive_autonomy_attempt_acks k ON a.attempt_id=k.attempt_id
            WHERE a.task_id=? AND k.attempt_id IS NULL LIMIT 1""",(tid,)).fetchone()
        if current>=expiry(task["expires_at"]) and (task["state"] not in tasks.TERMINAL or unresolved_expired):
            out.append(settle(con,tid,task["revision"],task["task_sha256"],current))
    if any(tasks.load(con,r["task"]["task_id"])!=r["task"] or settle(con,r["task"]["task_id"],r["task"]["revision"],r["task"]["task_sha256"],current)!=r for r in out):
        raise ValueError("autonomy_expiry_sweep_readback_changed")
    return {"schema":SCHEMA,"observed_at":scheduler.stamp(current),"settled":out,
        "scanned_count":min(limit,len(rows)),"next_after":rows[limit-1][0] if len(rows)>limit else None,
        "automatic_replay":False,"execution_allowed":False,"grants_authority":False}
