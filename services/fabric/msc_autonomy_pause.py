"""PR37-169: persistent pause and bounded, nonblocking local drain observation."""
from services.fabric.msc_autonomy_atomic import atomic
import json
from datetime import timedelta
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,ID,HEX,unique
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-ADMISSION-CONTROL-1.0"
MAX_DRAIN_SECONDS=60
MAX_HISTORY=256
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_admission_controls(
    revision INTEGER PRIMARY KEY CHECK(revision BETWEEN 1 AND 256),
    receipt_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_emergency_latch(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),revision INTEGER NOT NULL,
    control_sha256 TEXT NOT NULL);"""

def genesis():
    return {"schema":SCHEMA,"revision":0,"state":"OPEN","control_sha256":digest([SCHEMA,"genesis"])}

def load(con):
    previous=genesis();last_stop=None;used_grants=set()
    rows=con.execute("SELECT revision,receipt_json FROM cognitive_autonomy_admission_controls ORDER BY revision LIMIT ?",(MAX_HISTORY+1,)).fetchall()
    if len(rows)>MAX_HISTORY:
        raise ValueError("autonomy_control_history_limit")
    for seq,raw in rows:
        if type(raw) is not str or len(raw)>16384:
            raise ValueError("autonomy_control_receipt_limit")
        r=json.loads(raw,object_pairs_hook=unique)
        if (type(r) is not dict or r.get("schema")!=SCHEMA or seq!=previous["revision"]+1
            or type(r.get("revision")) is not int or r.get("revision")!=seq or r.get("previous_sha256")!=previous["control_sha256"]
            or (previous["state"],r.get("state")) not in (("OPEN","PAUSED"),("OPEN","EMERGENCY_STOPPED"),("PAUSED","EMERGENCY_STOPPED"),("PAUSED","OPEN"),("EMERGENCY_STOPPED","OPEN"))
            or r.get("control_sha256")!=digest({k:v for k,v in r.items() if k!="control_sha256"})
            or r.get("execution_allowed") is not False or r.get("grants_authority") is not False
            or r.get("automatic_resume") is not False):
            raise ValueError("autonomy_control_history_invalid")
        fields={"schema","revision","state","previous_sha256","changed_at","drain_deadline","automatic_resume","execution_allowed","grants_authority","control_sha256"}
        if r["state"] in ("EMERGENCY_STOPPED","OPEN"):
            fields|={"grant_id","operator","grant_fingerprint","grant_expires_at"}
        if r["state"]=="OPEN":
            fields|={"resume_preview_sha256","local_resume_only","native_worker_quiescence_verified"}
        if set(r)!=fields or (seq==MAX_HISTORY and r["state"]=="OPEN"):
            raise ValueError("autonomy_control_history_fields_invalid")
        changed=expiry(r["changed_at"]);deadline=expiry(r["drain_deadline"])
        if not changed<=deadline<=changed+timedelta(seconds=MAX_DRAIN_SECONDS):
            raise ValueError("autonomy_control_deadline_invalid")
        if previous["revision"] and changed<expiry(previous["changed_at"]):
            raise ValueError("autonomy_control_clock_invalid")
        if r["state"] in ("EMERGENCY_STOPPED","OPEN"):
            fingerprint=r.get("grant_fingerprint")
            if type(fingerprint) is not str or fingerprint in used_grants:
                raise ValueError("autonomy_control_grant_reused")
            used_grants.add(fingerprint)
        if r["state"]=="EMERGENCY_STOPPED":
            if (deadline!=changed or not changed<expiry(r["grant_expires_at"])
                or any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("grant_id","operator"))
                or type(r["grant_fingerprint"]) is not str or not HEX.fullmatch(r["grant_fingerprint"])):
                raise ValueError("autonomy_emergency_control_invalid")
            last_stop=(seq,r["control_sha256"])
        if r["state"]=="OPEN":
            if (deadline!=changed or not changed<expiry(r["grant_expires_at"])
                or any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("grant_id","operator"))
                or any(type(r[k]) is not str or not HEX.fullmatch(r[k]) for k in ("grant_fingerprint","resume_preview_sha256"))
                or r.get("local_resume_only") is not True or r.get("native_worker_quiescence_verified") is not False):
                raise ValueError("autonomy_resume_control_invalid")
        previous=r
    latch=con.execute("SELECT revision,control_sha256 FROM cognitive_autonomy_emergency_latch WHERE singleton=1").fetchone()
    if (tuple(latch) if latch is not None else None)!=last_stop:
        raise ValueError("autonomy_emergency_latch_mismatch")
    return previous

def require_open(con):
    state=load(con)["state"]
    if state=="EMERGENCY_STOPPED":
        raise PermissionError("autonomy_emergency_stopped")
    if state!="OPEN":
        raise PermissionError("autonomy_admission_paused")

@atomic
def pause(con,expected_revision,seconds,now):
    """Trusted internal stop-only operation. No resume or execution capability."""
    from services.fabric import msc_autonomy_scheduler as scheduler
    scheduler.tx(con);current=clock(now)
    if type(expected_revision) is not int or type(seconds) is not int or not 0<=seconds<=MAX_DRAIN_SECONDS:
        raise ValueError("autonomy_pause_request_invalid")
    old=load(con)
    if old["revision"]!=expected_revision or old["state"]!="OPEN" or old["revision"]>=MAX_HISTORY-1:
        raise PermissionError("autonomy_pause_revision_or_state_changed")
    if old["revision"] and current<expiry(old["changed_at"]):
        raise PermissionError("autonomy_pause_clock_regressed")
    material={"schema":SCHEMA,"revision":old["revision"]+1,"state":"PAUSED","previous_sha256":old["control_sha256"],
        "changed_at":scheduler.stamp(current),"drain_deadline":scheduler.stamp(current+timedelta(seconds=seconds)),
        "automatic_resume":False,"execution_allowed":False,"grants_authority":False}
    r={**material,"control_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_admission_controls VALUES(?,?)",(r["revision"],json.dumps(r,sort_keys=True)))
    if load(con)!=r:
        raise ValueError("autonomy_pause_persistence_invalid")
    return r

def orphan_evidence(con):
    """Check local evidence independently of the task scan."""
    pairs=(("cognitive_autonomy_task_events","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_attempts","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_attempt_acks","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_retry_classifications","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_retry_debits","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_dispatch_holds","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_cancellations","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_dependencies","child_task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_conflict_locks","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_review_lease_history","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_review_leases","task_id","cognitive_autonomy_tasks","task_id"))
    return [table for table,key,parent,parent_key in pairs if con.execute(
        f"SELECT 1 FROM {table} e LEFT JOIN {parent} p ON e.{key}=p.{parent_key} WHERE p.{parent_key} IS NULL LIMIT 1").fetchone()]

def review_runs_present(con):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name IN ('cognitive_autonomy_runs','cognitive_autonomy_budgets') LIMIT 1").fetchone() is not None

def drain(con,now,*,after="",limit=8,include_review_runs=False):
    """Report unresolved local reservations, attempts and effect holds; never wait."""
    from services.fabric import msc_autonomy_scheduler as scheduler
    from services.fabric import msc_autonomy_tasks as tasks
    from services.fabric import msc_autonomy_attempts as attempts
    from services.fabric import msc_autonomy_dispatch_uncertainty as uncertainty
    from services.fabric import msc_autonomy_cancellation as cancellation
    from services.fabric import msc_autonomy_conflict_locks as conflicts
    from services.fabric import msc_autonomy_review_leases as leases
    scheduler.tx(con);current=clock(now);control=load(con)
    if type(after) is not str or (after and (len(after)!=64 or any(c not in "0123456789abcdef" for c in after))) or type(limit) is not int or not 1<=limit<=32:
        raise ValueError("autonomy_drain_page_invalid")
    if control["revision"] and current<expiry(control["changed_at"]):
        raise PermissionError("autonomy_drain_clock_regressed")
    ids=con.execute("SELECT task_id FROM cognitive_autonomy_tasks ORDER BY task_id LIMIT ?",(tasks.MAX_TASKS+1,)).fetchall()
    if len(ids)>tasks.MAX_TASKS:
        raise ValueError("autonomy_drain_registry_limit")
    orphaned=orphan_evidence(con)
    unresolved=[]
    for (tid,) in ids:
        task=tasks.load(con,tid)
        hold=uncertainty.load(con,tid)
        lock=conflicts.load(con,tid)
        lease=leases.load(con,tid)
        if (lease and current<expiry(lease["issued_at"])) or (lock and current<expiry(lock["acquired_at"])):
            raise PermissionError("autonomy_drain_clock_regressed")
        cancellation_missing=False
        if task["state"]=="CANCELLED":
            cancellation_missing=cancellation.status(con,tid)["legacy_cancellation"]
        rows=con.execute("SELECT attempt_id FROM cognitive_autonomy_attempts WHERE task_id=? ORDER BY generation LIMIT ?",(tid,attempts.MAX_ATTEMPTS+1)).fetchall()
        if len(rows)>attempts.MAX_ATTEMPTS:
            raise ValueError("autonomy_drain_attempt_limit")
        pending=[]
        for (aid,) in rows:
            pair=attempts.load(con,aid)
            if current<expiry(pair["start"]["recorded_at"]) or (pair["ack"] and current<expiry(pair["ack"]["recorded_at"])):
                raise PermissionError("autonomy_drain_clock_regressed")
            if pair["ack"] is None:
                pending.append(aid)
        if current<expiry(task["changed_at"]) or (hold and current<expiry(hold["reported_at"])):
            raise PermissionError("autonomy_drain_clock_regressed")
        retained_uncertainty=[]
        for (raw,) in con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? ORDER BY revision",(tid,)):
            event=tasks.verify(raw,"event_sha256")
            if event["reason"]=="dispatch_uncertain":
                retained_uncertainty.append(event["event_sha256"])
        if task["state"]=="RESERVED" or pending or hold or lock or retained_uncertainty or cancellation_missing:
            unresolved.append({"task_id":tid,"state":task["state"],"task_sha256":task["task_sha256"],
                "pending_attempt_ids":pending,"hold_sha256":hold["receipt_sha256"] if hold else None,
                "uncertainty_event_sha256":retained_uncertainty,
                "conflict_lock_sha256":lock["lock_sha256"] if lock else None})
    run_inventory=None
    if include_review_runs or review_runs_present(con):
        from services.fabric import msc_autonomy_runs as runs
        run_inventory=runs.stop_inventory(con,current)
    run_count=run_inventory["active_count"] if run_inventory is not None else 0
    total_unresolved=len(unresolved)+run_count+len(orphaned)
    timed_out=control["state"]!="OPEN" and current>=expiry(control["drain_deadline"])
    state="OPEN" if control["state"]=="OPEN" else ("DRAINED_LOCAL" if not total_unresolved else ("HELD_UNRESOLVED" if timed_out else "DRAINING"))
    page=[r for r in unresolved if r["task_id"]>after][:limit+1]
    if load(con)!=control or orphan_evidence(con)!=orphaned:
        raise ValueError("autonomy_drain_control_changed")
    return {"control":control,"drain_state":state,"unresolved_count":total_unresolved,"entries":page[:limit],
        "review_run_inventory":run_inventory,"orphan_evidence_tables":orphaned,
        "next_after":page[limit-1]["task_id"] if len(page)>limit else None,"deadline_elapsed":timed_out,
        "native_worker_quiescence_verified":False,"automatic_resume":False,"execution_allowed":False,"grants_authority":False}
