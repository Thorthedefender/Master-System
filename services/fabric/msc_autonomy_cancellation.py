"""PR37-168: durable task cancellation fence with unresolved-attempt evidence.

Cancellation prevents further local work; it does not claim that an external
worker stopped or that an external effect was reversed.
"""
import json
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_attempts as attempts
from services.fabric import msc_autonomy_review_leases as leases
from services.fabric import msc_autonomy_dispatch_uncertainty as uncertainty
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,HEX,unique
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-CANCELLATION-1.0"

def load(con,tid):
    row=con.execute("SELECT receipt_json FROM cognitive_autonomy_cancellations WHERE task_id=?",(tid,)).fetchone()
    if row is None:
        return None
    if len(row[0])>65536:
        raise ValueError("autonomy_cancellation_receipt_limit")
    r=json.loads(row[0],object_pairs_hook=unique);task=tasks.load(con,tid)
    if (type(r) is not dict or set(r)!={"schema","task_id","schedule_id","nomination_sha256","previous_task_sha256","task_sha256","task_revision","recorded_at","lease_sha256","pending_at_cancellation","hold_sha256_at_cancellation","reconciliation_required_at_cancellation","future_work_allowed","external_worker_stopped","external_effect_verified","execution_allowed","grants_authority","receipt_sha256"} or r.get("schema")!=SCHEMA or r.get("task_id")!=tid
        or r.get("task_sha256")!=task["task_sha256"] or type(r.get("task_revision")) is not int or r.get("task_revision")!=task["revision"]
        or r.get("schedule_id")!=task["schedule_id"] or r.get("nomination_sha256")!=task["nomination_sha256"]
        or task["state"]!="CANCELLED" or r.get("recorded_at")!=task["changed_at"]
        or r.get("receipt_sha256")!=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        or r.get("future_work_allowed") is not False or r.get("external_effect_verified") is not False
        or r.get("external_worker_stopped") is not False or r.get("execution_allowed") is not False
        or r.get("grants_authority") is not False):
        raise ValueError("autonomy_cancellation_receipt_invalid")
    if task["revision"]<2 or tasks.at_revision(con,tid,task["revision"]-1)["task_sha256"]!=r.get("previous_task_sha256"):
        raise ValueError("autonomy_cancellation_previous_task_mismatch")
    pending=r.get("pending_at_cancellation")
    if (type(pending) is not list or len(pending)>attempts.MAX_ATTEMPTS
        or any(type(r.get(k)) is not str or not HEX.fullmatch(r[k]) for k in ("previous_task_sha256",))
        or any(r.get(k) is not None and (type(r[k]) is not str or not HEX.fullmatch(r[k])) for k in ("lease_sha256","hold_sha256_at_cancellation"))
        or r.get("reconciliation_required_at_cancellation") is not bool(pending or r["hold_sha256_at_cancellation"])):
        raise ValueError("autonomy_cancellation_snapshot_invalid")
    seen=set();generations=[]
    for item in pending:
        if (type(item) is not dict or set(item)!={"attempt_id","start_sha256","generation"}
            or type(item["generation"]) is not int or not 1<=item["generation"]<=tasks.MAX_EVENTS
            or item["attempt_id"]!=attempts.identity(tid,item["generation"])
            or type(item["start_sha256"]) is not str or not HEX.fullmatch(item["start_sha256"])
            or item["attempt_id"] in seen):
            raise ValueError("autonomy_cancellation_snapshot_invalid")
        seen.add(item["attempt_id"]);generations.append(item["generation"])
    if generations!=sorted(generations):
        raise ValueError("autonomy_cancellation_snapshot_order_invalid")
    return r

def require_not_cancelled(con,task):
    # Either the terminal lifecycle or a retained fence is sufficient to deny.
    if task["state"]=="CANCELLED" or con.execute("SELECT 1 FROM cognitive_autonomy_cancellations WHERE task_id=?",(task["task_id"],)).fetchone():
        raise PermissionError("autonomy_task_cancelled")

def record_transition(con,before,after,now):
    """Called inside the same write transaction as the terminal transition."""
    scheduler.tx(con);current=clock(now);tid=after["task_id"]
    if (before["task_id"]!=tid or before["state"] not in ("QUEUED","RESERVED","HELD")
        or after["state"]!="CANCELLED" or after["revision"]!=before["revision"]+1
        or after["changed_at"]!=scheduler.stamp(current) or tasks.load(con,tid)!=after):
        raise ValueError("autonomy_cancellation_transition_invalid")
    if load(con,tid) is not None:
        raise PermissionError("autonomy_cancellation_already_recorded")
    lease=leases.load(con,tid)
    hold=uncertainty.load(con,tid)
    ids=con.execute("SELECT attempt_id FROM cognitive_autonomy_attempts WHERE task_id=? ORDER BY generation LIMIT ?",(tid,attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(ids)>attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_cancellation_attempt_limit")
    pending=[]
    for (aid,) in ids:
        pair=attempts.load(con,aid)
        if current<expiry(pair["start"]["recorded_at"]) or (pair["ack"] and current<expiry(pair["ack"]["recorded_at"])):
            raise PermissionError("autonomy_cancellation_clock_regressed")
        if pair["ack"] is None:
            pending.append({"attempt_id":aid,"start_sha256":pair["start"]["receipt_sha256"],"generation":pair["start"]["generation"]})
    if hold is not None and current<expiry(hold["reported_at"]):
        raise PermissionError("autonomy_cancellation_clock_regressed")
    material={"schema":SCHEMA,"task_id":tid,"schedule_id":after["schedule_id"],
        "nomination_sha256":after["nomination_sha256"],"previous_task_sha256":before["task_sha256"],
        "task_sha256":after["task_sha256"],"task_revision":after["revision"],"recorded_at":after["changed_at"],
        "lease_sha256":lease["lease_sha256"] if lease else None,"pending_at_cancellation":pending,
        "hold_sha256_at_cancellation":hold["receipt_sha256"] if hold else None,
        "reconciliation_required_at_cancellation":bool(pending or hold),
        "future_work_allowed":False,"external_worker_stopped":False,"external_effect_verified":False,
        "execution_allowed":False,"grants_authority":False}
    r={**material,"receipt_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_cancellations VALUES(?,?)",(tid,json.dumps(r,sort_keys=True)))
    if load(con,tid)!=r or status(con,tid)["receipt"]!=r:
        raise ValueError("autonomy_cancellation_persistence_invalid")
    return r

def status(con,tid):
    """Show historical cancellation and current unresolved evidence separately."""
    scheduler.tx(con);task=tasks.load(con,tid);r=load(con,tid)
    if task["state"]!="CANCELLED":
        raise PermissionError("autonomy_cancellation_not_found")
    hold=uncertainty.load(con,tid)
    ids=con.execute("SELECT attempt_id FROM cognitive_autonomy_attempts WHERE task_id=? ORDER BY generation LIMIT ?",(tid,attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(ids)>attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_cancellation_attempt_limit")
    unresolved=[]
    for (aid,) in ids:
        pair=attempts.load(con,aid)
        if pair["ack"] is None:
            unresolved.append(aid)
    if r is not None:
        lease=leases.load(con,tid)
        if r["lease_sha256"]!=(lease["lease_sha256"] if lease else None):
            raise ValueError("autonomy_cancellation_lease_evidence_missing")
        if r["hold_sha256_at_cancellation"] is not None and (hold is None or hold["receipt_sha256"]!=r["hold_sha256_at_cancellation"]):
            raise ValueError("autonomy_cancellation_hold_evidence_missing")
        recorded=expiry(r["recorded_at"])
        if (lease and expiry(lease["issued_at"])>recorded) or (hold and expiry(hold["reported_at"])<recorded and hold["receipt_sha256"]!=r["hold_sha256_at_cancellation"]):
            raise ValueError("autonomy_cancellation_unpinned_prior_evidence")
        pinned={item["attempt_id"] for item in r["pending_at_cancellation"]}
        for (aid,) in ids:
            pair=attempts.load(con,aid)
            if expiry(pair["start"]["recorded_at"])>recorded:
                raise ValueError("autonomy_cancellation_attempt_started_after_terminal")
            if (pair["ack"] is None or expiry(pair["ack"]["recorded_at"])>recorded) and aid not in pinned:
                raise ValueError("autonomy_cancellation_pending_evidence_omitted")
        for item in r["pending_at_cancellation"]:
            pair=attempts.load(con,item["attempt_id"])
            if (pair is None or (pair["start"]["task_id"],pair["start"]["generation"],pair["start"]["receipt_sha256"])!=(tid,item["generation"],item["start_sha256"])
                or expiry(pair["start"]["recorded_at"])>expiry(r["recorded_at"])
                or (pair["ack"] and expiry(pair["ack"]["recorded_at"])<expiry(r["recorded_at"]))):
                raise ValueError("autonomy_cancellation_evidence_missing")
    from services.fabric import msc_autonomy_conflict_locks as conflicts
    lock=conflicts.load(con,tid)
    if tasks.load(con,tid)!=task or load(con,tid)!=r or uncertainty.load(con,tid)!=hold:
        raise ValueError("autonomy_cancellation_status_changed")
    return {"schema":SCHEMA,"task_id":tid,"task_sha256":task["task_sha256"],"receipt":r,
        "legacy_cancellation":r is None,"unresolved_attempt_ids":unresolved,
        "reconciliation_required":bool(r is None or unresolved or hold or lock),"current_hold_sha256":hold["receipt_sha256"] if hold else None,
        "retained_lock_sha256":lock["lock_sha256"] if lock else None,
        "future_work_allowed":False,"external_worker_stopped":False,"external_effect_verified":False,
        "execution_allowed":False,"grants_authority":False}
