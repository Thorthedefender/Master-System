"""PR37-163: closed failure taxonomy for local review attempts.

Only explicitly typed local transient conditions are retry candidates.
A classification is reported evidence, never proof of a safe external retry.
"""
import json
from types import MappingProxyType
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_attempts as attempts
from services.fabric import msc_autonomy_review_leases as leases
from services.fabric import msc_autonomy_dispatch_uncertainty as uncertainty
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-RETRY-CLASSIFICATION-1.0"
CODES=MappingProxyType({
    "local_store_busy":"LOCAL_TRANSIENT",
    "local_capacity_unavailable":"LOCAL_TRANSIENT",
    "permission_denied":"PERMANENT_HOLD",
    "integrity_invalid":"PERMANENT_HOLD",
    "invalid_input":"PERMANENT_HOLD",
    "policy_revoked":"PERMANENT_HOLD",
    "unsupported_action":"PERMANENT_HOLD",
    "transport_timeout":"RECONCILE",
    "connection_lost":"RECONCILE",
    "acknowledgment_missing":"RECONCILE",
    "process_interrupted":"RECONCILE",
    "unknown_failure":"RECONCILE",
})

def normalize(code):
    if type(code) is not str or not 1<=len(code)<=128:
        raise ValueError("autonomy_failure_code_invalid")
    return code if code in CODES else "unknown_failure"

def load(con,start,ack):
    row=con.execute("SELECT receipt_json FROM cognitive_autonomy_retry_classifications WHERE attempt_id=?",(start["attempt_id"],)).fetchone()
    if row is None:
        raise ValueError("autonomy_retry_classification_missing")
    r=json.loads(row[0])
    if (type(r) is not dict or r.get("schema")!=SCHEMA or r.get("receipt_sha256")!=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        or (r.get("attempt_id"),r.get("start_sha256"),r.get("task_id"),r.get("schedule_id"),r.get("generation"))!=
        (start["attempt_id"],start["receipt_sha256"],start["task_id"],start["schedule_id"],start["generation"])
        or r.get("code") not in CODES or r.get("disposition")!=CODES[r["code"]]
        or type(r.get("generation")) is not int or r.get("local_retry_candidate") is not (r["disposition"]=="LOCAL_TRANSIENT")
        or ack.get("phase")!="ACKNOWLEDGED" or ack.get("reason")!="local_failure_classified"
        or (ack.get("attempt_id"),ack.get("start_sha256"))!=(start["attempt_id"],start["receipt_sha256"])
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False
        or r.get("external_retry_allowed") is not False or r.get("external_effect_verified") is not False
        or ack.get("classification_sha256")!=r["receipt_sha256"] or ack["recorded_at"]!=r["recorded_at"]):
        raise ValueError("autonomy_retry_classification_invalid")
    if expiry(r["recorded_at"])<expiry(start["recorded_at"]):
        raise ValueError("autonomy_retry_classification_clock")
    if r["disposition"]=="LOCAL_TRANSIENT":
        task=tasks.load(con,start["task_id"])
        lease=leases.load(con,start["task_id"])
        at=expiry(r["recorded_at"])
        successor=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=?",
            (start["task_id"],start["task_revision"]+1)).fetchone()
        if (at>=expiry(task["expires_at"]) or lease is None
            or (lease["generation"]==start["generation"] and at>=expiry(lease["expires_at"]))
            or (successor and at>expiry(tasks.verify(successor[0],"event_sha256")["changed_at"]))):
            raise ValueError("autonomy_retry_classification_outside_reservation")
    if r["disposition"]=="RECONCILE":
        hold=uncertainty.load(con,start["task_id"])
        if (hold is None or r["hold_sha256"]!=hold["receipt_sha256"] or ack["hold_sha256"]!=r["hold_sha256"]
            or (hold["generation"],hold["lease_sha256"])!=(start["generation"],start["lease_sha256"])
            or expiry(hold["reported_at"])>expiry(r["recorded_at"])
            or hold["reason"]!=(r["code"] if r["code"] in uncertainty.REASONS else "acknowledgment_missing")):
            raise ValueError("autonomy_retry_hold_missing")
    elif r["hold_sha256"] is not None or ack["hold_sha256"] is not None:
        raise ValueError("autonomy_retry_unexpected_hold")
    if r["disposition"]=="PERMANENT_HOLD":
        task=tasks.load(con,start["task_id"])
        if task["state"] not in tasks.TERMINAL:
            events=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision>? ORDER BY revision LIMIT ?",(start["task_id"],start["task_revision"],tasks.MAX_EVENTS+1)).fetchall()
            # The event budget may already prohibit further transitions; such
            # a task cannot start more work even without a new hold event.
            if task["revision"]<tasks.MAX_EVENTS-1 and not any(
                (ev:=tasks.verify(raw,"event_sha256"))["reason"]=="retry_classification_hold"
                and expiry(ev["changed_at"])==expiry(r["recorded_at"]) for (raw,) in events):
                raise ValueError("autonomy_retry_permanent_hold_missing")
    return r

def record(con,tid,generation,holder,token,expected_start_sha256,code,now,*,environ=None):
    scheduler.tx(con)
    # Preserve the caller's outer transaction while rolling back a failed classification/debit unit.
    con.execute("SAVEPOINT autonomy_classification_unit")
    try:
        result=_record(con,tid,generation,holder,token,expected_start_sha256,code,now,environ=environ)
    except BaseException:
        con.execute("ROLLBACK TO autonomy_classification_unit")
        con.execute("RELEASE autonomy_classification_unit")
        raise
    con.execute("RELEASE autonomy_classification_unit")
    return result

def _record(con,tid,generation,holder,token,expected_start_sha256,code,now,*,environ=None):
    current=clock(now);code=normalize(code);disposition=CODES[code]
    lease=uncertainty.authenticate(con,tid,generation,holder,token)
    prior=attempts.load(con,attempts.identity(tid,generation))
    if prior is None or (prior["start"]["receipt_sha256"],prior["start"]["lease_sha256"])!=(expected_start_sha256,lease["lease_sha256"]):
        raise PermissionError("autonomy_retry_attempt_pin_invalid")
    start=prior["start"]
    if prior["ack"] is not None:
        if prior["ack"]["reason"]!="local_failure_classified":
            raise PermissionError("autonomy_retry_attempt_already_acknowledged")
        saved=load(con,start,prior["ack"])
        if current<expiry(saved["recorded_at"]):
            raise PermissionError("autonomy_retry_clock_regressed")
        if saved["code"]!=code:
            raise PermissionError("autonomy_retry_classification_conflict")
        if saved["disposition"]=="LOCAL_TRANSIENT":
            from services.fabric import msc_autonomy_retry_budget as budget
            budget.validate(con,saved["schedule_id"],tasks.require_no_pending_attempt(con,saved["schedule_id"]),current)
        if uncertainty.authenticate(con,tid,generation,holder,token)!=lease:
            raise PermissionError("autonomy_retry_lease_changed")
        return saved
    if current<expiry(start["recorded_at"]):
        raise PermissionError("autonomy_retry_clock_regressed")
    hold=None
    if disposition=="LOCAL_TRANSIENT":
        leases.current_lease(con,tid,generation,holder,token,current,environ=environ)
    elif disposition=="RECONCILE":
        hold=uncertainty.load(con,tid)
        if hold is None:
            hold=uncertainty.record_bound(con,tasks.load(con,tid),lease,code if code in uncertainty.REASONS else "acknowledgment_missing",current)
        elif hold["lease_sha256"]!=lease["lease_sha256"] or hold["reason"]!=(code if code in uncertainty.REASONS else "acknowledgment_missing"):
            raise PermissionError("autonomy_retry_hold_lease_mismatch")
    else:
        # A denial may itself be caused by revocation. Accept the latest token
        # for evidence intake, without requiring or restoring the old grant.
        task=tasks.load(con,tid)
        if current<expiry(task["changed_at"]):
            raise PermissionError("autonomy_retry_clock_regressed")
        if task["state"] in ("QUEUED","RESERVED") and task["revision"]<tasks.MAX_EVENTS-1:
            tasks.transition(con,tid,task["revision"],task["task_sha256"],"HELD","retry_classification_hold",current)
    material={"schema":SCHEMA,"attempt_id":start["attempt_id"],"start_sha256":start["receipt_sha256"],
        "task_id":tid,"schedule_id":start["schedule_id"],"generation":generation,
        "code":code,"disposition":disposition,"local_retry_candidate":disposition=="LOCAL_TRANSIENT",
        "recorded_at":scheduler.stamp(current),"hold_sha256":hold["receipt_sha256"] if hold else None,
        "execution_allowed":False,"grants_authority":False,"external_retry_allowed":False,"external_effect_verified":False}
    r={**material,"receipt_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_retry_classifications VALUES(?,?)",(start["attempt_id"],json.dumps(r,sort_keys=True)))
    ack=attempts.append_ack(con,start,"local_failure_classified",current,hold,classification_sha256=r["receipt_sha256"])
    if disposition=="LOCAL_TRANSIENT":
        from services.fabric import msc_autonomy_retry_budget as budget
        budget.debit(con,r,current)
        leases.current_lease(con,tid,generation,holder,token,current,environ=environ)
    if attempts.load(con,start["attempt_id"])!={"start":start,"ack":ack} or load(con,start,ack)!=r or uncertainty.authenticate(con,tid,generation,holder,token)!=lease:
        raise ValueError("autonomy_retry_classification_readback")
    return r

def require_retry_admission(con,sid,now):
    from services.fabric import msc_autonomy_retry_backoff as backoff
    return backoff.require_admission(con,sid,now)
