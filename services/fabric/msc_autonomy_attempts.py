"""PR37-162: append-only review attempt identities and acknowledgments.

No attempt receipt permits sending external requests. Incomplete attempts
block another reservation until explicit reconciliation; no automatic retry.
"""
from services.fabric.msc_autonomy_atomic import atomic
import json
from datetime import timedelta
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_review_leases as leases
from services.fabric import msc_autonomy_dispatch_uncertainty as uncertainty
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,HEX,unique
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-REVIEW-ATTEMPT-1.0"
ACKS=frozenset({"review_recorded","abandoned_before_dispatch","dispatch_uncertain","lease_expired","local_failure_classified"})
MAX_ATTEMPTS=32
MAX_RECEIPT=65536
COMMON_FIELDS={"schema","attempt_id","phase","reason","recorded_at","execution_allowed",
    "grants_authority","external_effect_verified","receipt_sha256"}
START_FIELDS=COMMON_FIELDS|{"task_id","schedule_id","nomination_sha256","generation",
    "lease_sha256","task_revision","task_sha256"}
ACK_FIELDS=COMMON_FIELDS|{"start_sha256","hold_sha256"}

def identity(tid,generation):
    return digest([SCHEMA,tid,generation])

def seal(material):
    return {**material,"receipt_sha256":digest(material)}

def verify(raw):
    if type(raw) is not str or len(raw)>MAX_RECEIPT:
        raise ValueError("autonomy_attempt_receipt_limit")
    try:
        r=json.loads(raw,object_pairs_hook=unique)
        if type(r) is not dict:
            raise ValueError()
        if r.get("phase")=="STARTED":
            fields=START_FIELDS|({"resource_recheck"} if "resource_recheck" in r else set())
        elif r.get("phase")=="ACKNOWLEDGED":
            fields=ACK_FIELDS|({"classification_sha256"} if r.get("reason")=="local_failure_classified" else set())
        else:
            raise ValueError()
        if (set(r)!=fields or r.get("schema")!=SCHEMA
            or r.get("receipt_sha256")!=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
            or r.get("execution_allowed") is not False or r.get("grants_authority") is not False
            or r.get("external_effect_verified") is not False):
            raise ValueError()
        expiry(r["recorded_at"])
        return r
    except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
        raise ValueError("autonomy_attempt_receipt_invalid") from None

def load(con,aid):
    row=con.execute("""SELECT task_id,schedule_id,generation,
        CASE WHEN typeof(receipt_json)='text' AND length(CAST(receipt_json AS BLOB))<=? THEN receipt_json END
        FROM cognitive_autonomy_attempts WHERE attempt_id=?""",(MAX_RECEIPT,aid)).fetchone()
    if row is None:
        for table in ("cognitive_autonomy_attempt_acks","cognitive_autonomy_retry_classifications","cognitive_autonomy_retry_debits"):
            if con.execute("SELECT 1 FROM "+table+" WHERE attempt_id=?",(aid,)).fetchone():
                raise ValueError("autonomy_attempt_orphan_evidence")
        return None
    tid,sid,generation,raw=row;r=verify(raw)
    if (r["attempt_id"],r["task_id"],r["schedule_id"],r["generation"])!=(aid,tid,sid,generation) or aid!=identity(tid,generation) or r["phase"]!="STARTED" or r["reason"]!="local_review_started":
        raise ValueError("autonomy_attempt_binding_invalid")
    task=tasks.load(con,tid)
    if (task["schedule_id"],task["nomination_sha256"])!=(sid,r["nomination_sha256"]):
        raise ValueError("autonomy_attempt_task_binding_invalid")
    lease=leases.load(con,tid)
    if (type(r["generation"]) is not int or not 1<=generation<=tasks.MAX_EVENTS or lease is None or generation>lease["generation"]
        or type(r.get("task_revision")) is not int or not 2<=r["task_revision"]<=task["revision"]
        or any(type(r.get(k)) is not str or not HEX.fullmatch(r[k]) for k in ("task_sha256","lease_sha256"))):
        raise ValueError("autonomy_attempt_reservation_binding_invalid")
    original_lease=leases.historical(con,tid,generation)
    if ((r["task_revision"],r["task_sha256"],r["lease_sha256"])!=(original_lease["task_revision"],original_lease["task_sha256"],original_lease["lease_sha256"])
        or not expiry(original_lease["issued_at"])<=expiry(r["recorded_at"])<expiry(original_lease["expires_at"])):
        raise ValueError("autonomy_attempt_original_lease_binding_invalid")
    event=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=?",(tid,r["task_revision"])).fetchone()
    if event is None:
        raise ValueError("autonomy_attempt_reservation_missing")
    e=tasks.verify(event[0],"event_sha256");at=expiry(r["recorded_at"]);issued=expiry(e["changed_at"])
    if (e["to_state"]!="RESERVED" or not issued<=at<min(issued+timedelta(seconds=leases.MAX_SECONDS),expiry(task["expires_at"]))
        or (generation==lease["generation"] and ((r["task_revision"],r["task_sha256"],r["lease_sha256"])!=(lease["task_revision"],lease["task_sha256"],lease["lease_sha256"]) or at>=expiry(lease["expires_at"])))
        or (generation<lease["generation"] and r["task_revision"]>=lease["task_revision"])):
        raise ValueError("autonomy_attempt_reservation_binding_invalid")
    successor=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=?",(tid,r["task_revision"]+1)).fetchone()
    if successor and at>expiry(tasks.verify(successor[0],"event_sha256")["changed_at"]):
        raise ValueError("autonomy_attempt_start_after_reservation_end")
    count=con.execute("""SELECT COUNT(*) FROM cognitive_autonomy_task_events WHERE task_id=? AND revision<=?
        AND json_extract(receipt_json,'$.to_state')='RESERVED'""",(tid,r["task_revision"])).fetchone()[0]
    if count!=generation:
        raise ValueError("autonomy_attempt_generation_history_invalid")
    if r["task_sha256"]!=tasks.at_revision(con,tid,r["task_revision"])["task_sha256"]:
        raise ValueError("autonomy_attempt_historical_task_pin_invalid")
    if "resource_recheck" in r:
        from services.fabric import msc_autonomy_resource_admission as resources
        resources.verify_start_capacity(r["resource_recheck"],r)
    row=con.execute("""SELECT CASE WHEN typeof(receipt_json)='text' AND length(CAST(receipt_json AS BLOB))<=?
        THEN receipt_json END FROM cognitive_autonomy_attempt_acks WHERE attempt_id=?""",(MAX_RECEIPT,aid)).fetchone()
    ack=verify(row[0]) if row else None
    if ack is not None:
        if ("classification_sha256" in ack)!=(ack["reason"]=="local_failure_classified"):
            raise ValueError("autonomy_attempt_ack_classification_pin_invalid")
        if ack["reason"] in ("review_recorded","abandoned_before_dispatch"):
            successor=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=?",(tid,r["task_revision"]+1)).fetchone()
            if successor and expiry(ack["recorded_at"])>expiry(tasks.verify(successor[0],"event_sha256")["changed_at"]):
                raise ValueError("autonomy_attempt_ack_after_reservation_end")
        if ack["reason"]!="local_failure_classified" and con.execute("SELECT 1 FROM cognitive_autonomy_retry_classifications WHERE attempt_id=?",(aid,)).fetchone():
            raise ValueError("autonomy_attempt_orphan_classification")
        if (ack["attempt_id"]!=aid or ack["start_sha256"]!=r["receipt_sha256"] or ack["phase"]!="ACKNOWLEDGED"
            or ack["reason"] not in ACKS or expiry(ack["recorded_at"])<expiry(r["recorded_at"])):
            raise ValueError("autonomy_attempt_ack_binding_invalid")
        if ack["reason"]=="local_failure_classified":
            from services.fabric import msc_autonomy_retry_classification as retry
            retry.load(con,r,ack)
        elif ack["reason"] in ("dispatch_uncertain","lease_expired"):
            if ack["reason"]=="lease_expired" and expiry(ack["recorded_at"])<expiry(original_lease["expires_at"]):
                raise ValueError("autonomy_attempt_expiry_not_elapsed")
            hold=uncertainty.load(con,tid)
            if (hold is None or hold["receipt_sha256"]!=ack["hold_sha256"] or hold["lease_sha256"]!=r["lease_sha256"]
                or hold["generation"]!=generation or expiry(hold["reported_at"])>expiry(ack["recorded_at"])):
                raise ValueError("autonomy_attempt_hold_missing")
        elif ack["hold_sha256"] is not None or expiry(ack["recorded_at"])>=expiry(original_lease["expires_at"]):
            raise ValueError("autonomy_attempt_unexpected_hold")
    return {"start":r,"ack":ack}

def pending(con,tid,generation):
    result=load(con,identity(tid,generation))
    return result["start"] if result and result["ack"] is None else None

@atomic
def start(con,tid,generation,holder,token,now,*,environ=None,recheck_resources=False,resource_sample=None):
    scheduler.tx(con);current=clock(now)
    from services.fabric import msc_autonomy_pause as admission
    admission.require_open(con)
    control=admission.load(con)
    from services.fabric import msc_autonomy_cancellation as cancellation
    task=tasks.load(con,tid)
    cancellation.require_not_cancelled(con,task)
    from services.fabric import msc_autonomy_task_expiry as deadline
    deadline.require_live(task,current)
    lease=uncertainty.authenticate(con,tid,generation,holder,token)
    task=leases.current_lease(con,tid,generation,holder,token,current,environ=environ)
    aid=identity(tid,generation);prior=load(con,aid)
    if prior:
        if current<expiry((prior["ack"] or prior["start"])["recorded_at"]):
            raise PermissionError("autonomy_attempt_clock_regressed")
        if prior["start"]["lease_sha256"]!=lease["lease_sha256"]:
            raise PermissionError("autonomy_attempt_lease_changed")
        if admission.load(con)!=control or leases.current_lease(con,tid,generation,holder,token,current,environ=environ)!=task:
            raise PermissionError("autonomy_attempt_admission_changed")
        return prior["start"]
    from services.fabric import msc_autonomy_dependencies as dependencies
    dependencies.require_satisfied(con,task,current)
    from services.fabric import msc_autonomy_conflict_locks as conflicts
    conflicts.require_fenced(con,task)
    from services.fabric import msc_autonomy_resource_admission as resources
    resources.require_pinned(lease)
    capacity=resources.require_start_capacity(con,task,lease,current,sample=resource_sample) if recheck_resources else None
    tasks.require_no_pending_attempt(con,task["schedule_id"])
    tasks.require_retry_admission(con,task["schedule_id"],current)
    if con.execute("SELECT COUNT(*) FROM cognitive_autonomy_attempts WHERE task_id=?",(tid,)).fetchone()[0]>=MAX_ATTEMPTS:
        raise PermissionError("autonomy_attempt_budget_exhausted")
    r=seal({"schema":SCHEMA,"attempt_id":aid,"task_id":tid,"schedule_id":task["schedule_id"],
        "nomination_sha256":task["nomination_sha256"],"generation":generation,
        "lease_sha256":lease["lease_sha256"],"task_revision":task["revision"],"task_sha256":task["task_sha256"],
        "phase":"STARTED","reason":"local_review_started","recorded_at":scheduler.stamp(current),
        **({"resource_recheck":capacity} if capacity is not None else {}),
        "execution_allowed":False,"grants_authority":False,"external_effect_verified":False})
    con.execute("INSERT INTO cognitive_autonomy_attempts VALUES(?,?,?,?,?)",
                (aid,tid,task["schedule_id"],generation,json.dumps(r,sort_keys=True)))
    if load(con,aid)!={"start":r,"ack":None}:
        raise ValueError("autonomy_attempt_start_readback")
    admission.require_open(con)
    if admission.load(con)!=control or leases.current_lease(con,tid,generation,holder,token,current,environ=environ)!=task:
        raise PermissionError("autonomy_attempt_lease_changed")
    return r

@atomic
def append_ack(con,start,reason,now,hold=None,*,classification_sha256=None):
    scheduler.tx(con);current=clock(now)
    if type(reason) is not str or reason not in ACKS or (reason=="local_failure_classified")!=(classification_sha256 is not None) or (reason in ("dispatch_uncertain","lease_expired") and hold is None):
        raise ValueError("autonomy_attempt_ack_reason_invalid")
    pair=load(con,start["attempt_id"])
    if pair is None or pair["start"]!=start or pair["ack"] is not None:
        raise PermissionError("autonomy_attempt_ack_start_changed")
    if current<expiry(start["recorded_at"]):
        raise PermissionError("autonomy_attempt_clock_regressed")
    before_task=tasks.load(con,start["task_id"])
    before_lease=leases.load(con,start["task_id"])
    material={"schema":SCHEMA,"attempt_id":start["attempt_id"],"start_sha256":start["receipt_sha256"],
        "phase":"ACKNOWLEDGED","reason":reason,"recorded_at":scheduler.stamp(current),
        "hold_sha256":hold["receipt_sha256"] if hold else None,
        "execution_allowed":False,"grants_authority":False,"external_effect_verified":False}
    if classification_sha256 is not None:
        material["classification_sha256"]=classification_sha256
    r=seal(material)
    con.execute("INSERT INTO cognitive_autonomy_attempt_acks VALUES(?,?)",(r["attempt_id"],json.dumps(r,sort_keys=True)))
    if load(con,r["attempt_id"])!={"start":start,"ack":r} or tasks.load(con,start["task_id"])!=before_task or leases.load(con,start["task_id"])!=before_lease:
        raise ValueError("autonomy_attempt_ack_readback")
    return r

@atomic
def acknowledge(con,tid,generation,holder,token,expected_start_sha256,reason,now,*,environ=None):
    scheduler.tx(con);current=clock(now)
    if type(reason) is not str or reason not in ACKS-{"lease_expired","local_failure_classified"}:
        raise ValueError("autonomy_attempt_ack_reason_invalid")
    lease=uncertainty.authenticate(con,tid,generation,holder,token)
    prior=load(con,identity(tid,generation))
    if prior is None or (prior["start"]["receipt_sha256"],prior["start"]["lease_sha256"])!=(expected_start_sha256,lease["lease_sha256"]):
        raise PermissionError("autonomy_attempt_start_pin_invalid")
    if prior["ack"]:
        if current<expiry(prior["ack"]["recorded_at"]):
            raise PermissionError("autonomy_attempt_clock_regressed")
        if prior["ack"]["reason"]!=reason:
            raise PermissionError("autonomy_attempt_ack_conflict")
        return prior["ack"]
    if current<expiry(prior["start"]["recorded_at"]):
        raise PermissionError("autonomy_attempt_clock_regressed")
    hold=None
    if reason=="dispatch_uncertain":
        hold=uncertainty.load(con,tid)
        if hold is None:
            hold=uncertainty.record_bound(con,tasks.load(con,tid),lease,"acknowledgment_missing",current)
        elif hold["lease_sha256"]!=lease["lease_sha256"]:
            raise PermissionError("autonomy_attempt_hold_lease_mismatch")
    else:
        leases.current_lease(con,tid,generation,holder,token,current,environ=environ,new_work=False)
    return append_ack(con,prior["start"],reason,current,hold)

@atomic
def recover(con,tid,revision,task_sha,now,*,environ=None):
    scheduler.tx(con);current=clock(now)
    task=tasks.load(con,tid);lease=leases.load(con,tid)
    if (type(revision) is not int or (task["revision"],task["task_sha256"])!=(revision,task_sha)):
        raise PermissionError("autonomy_attempt_recovery_stale")
    p=pending(con,tid,lease["generation"]) if lease else None
    if p is None:
        return leases.recover(con,tid,revision,task_sha,current,environ=environ)
    if p["lease_sha256"]!=lease["lease_sha256"] or current<expiry(lease["expires_at"]):
        raise PermissionError("autonomy_attempt_recovery_not_ready")
    if current<expiry(p["recorded_at"]):
        raise PermissionError("autonomy_attempt_clock_regressed")
    hold=uncertainty.load(con,tid)
    if hold is None:
        hold=uncertainty.record_bound(con,task,lease,"process_interrupted",current)
    elif hold["lease_sha256"]!=lease["lease_sha256"]:
        raise PermissionError("autonomy_attempt_hold_lease_mismatch")
    append_ack(con,p,"lease_expired",current,hold)
    return tasks.load(con,tid)
