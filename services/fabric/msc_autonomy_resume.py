"""PR37-171: explicit, separately authenticated local admission resume.

Does not authorize dispatch or assert physical worker quiescence.
"""
import hashlib
import hmac
import json
import os
from services.fabric import msc_autonomy_pause as admission
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric.msc_autonomy_modes import clock,status
from services.fabric.msc_plan_approval import expiry,unique,ID,HEX
from services.fabric.msc_goal_normalization import digest

ENV="MSC_MASTER_AUTONOMY_RESUME_GRANTS"
SCHEMA="MSC-AUTONOMY-RESUME-PREVIEW-1.0"
FIELDS={"grant_id","operator","token_sha256","expected_revision","preview_sha256","expires_at"}

def preview(con,now,*,environ=None,include_review_runs=False):
    scheduler.tx(con);current=clock(now)
    control=admission.load(con)
    return _preview(con,current,control,environ=environ,include_review_runs=include_review_runs)

def _preview(con,current,control,*,environ=None,include_review_runs=False):
    if control["state"] not in ("PAUSED","EMERGENCY_STOPPED"):
        raise PermissionError("autonomy_resume_not_stopped")
    drain=admission.drain(con,current,include_review_runs=include_review_runs)
    cfg=scheduler.config(con);desired=scheduler.policy(environ)
    schedule_inventory=scheduler.preview(con,environ=environ)
    mode=status(con,environ=environ,now=current)
    blockers=[]
    if drain["unresolved_count"]:
        blockers.append("unresolved_local_work")
    if cfg.get("policy_sha256")!=digest(desired) or not cfg["revision"]:
        blockers.append("schedule_policy_not_reconciled")
    if mode["effective_mode"]=="OFF":
        blockers.append("current_mode_unavailable")
    # Reserve at least one future stop slot; never reopen at the history cap.
    if control["revision"]>=admission.MAX_HISTORY-1:
        blockers.append("control_history_capacity")
    ids=con.execute("SELECT task_id FROM cognitive_autonomy_tasks ORDER BY task_id LIMIT ?",(tasks.MAX_TASKS+1,)).fetchall()
    if len(ids)>tasks.MAX_TASKS:
        raise ValueError("autonomy_resume_registry_limit")
    from services.fabric import msc_autonomy_dependencies as dependencies
    task_heads=[]
    for (tid,) in ids:
        task=tasks.load(con,tid)
        manifest=dependencies.load(con,task)
        if manifest:
            for spec in manifest["parents"]:
                parent=dependencies.bind_parent(con,task,spec["parent_task_id"])
                if parent["nomination_sha256"]!=spec["nomination_sha256"]:
                    raise ValueError("autonomy_resume_dependency_binding_invalid")
        task_heads.append([tid,task["task_sha256"]])
    # Refuse orphaned evidence rather than treating a missing task/attempt as quiescence.
    for table,key,parent,parent_key in (
        ("cognitive_autonomy_task_events","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_attempts","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_attempt_acks","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_retry_classifications","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_retry_debits","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_dispatch_holds","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_cancellations","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_dependencies","child_task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_conflict_locks","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_review_lease_history","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_review_leases","task_id","cognitive_autonomy_tasks","task_id")):
        if con.execute(f"SELECT 1 FROM {table} e LEFT JOIN {parent} p ON e.{key}=p.{parent_key} WHERE p.{parent_key} IS NULL LIMIT 1").fetchone():
            blockers.append("orphaned_local_evidence")
    # Drain already validates attempt receipts, cancellation evidence and holds.
    # Pin all retained local evidence, not just the first displayed drain page.
    evidence=[]
    for table,key in (("cognitive_autonomy_task_events","task_id"),("cognitive_autonomy_attempts","attempt_id"),("cognitive_autonomy_attempt_acks","attempt_id"),
                      ("cognitive_autonomy_dispatch_holds","task_id"),("cognitive_autonomy_retry_debits","attempt_id"),
                      ("cognitive_autonomy_retry_classifications","attempt_id"),("cognitive_autonomy_cancellations","task_id"),
                      ("cognitive_autonomy_dependencies","child_task_id"),("cognitive_autonomy_conflict_locks","task_id"),
                      ("cognitive_autonomy_review_lease_history","task_id"),("cognitive_autonomy_review_leases","task_id")):
        rows=con.execute("SELECT "+key+",receipt_json FROM "+table+" ORDER BY "+key+",receipt_json LIMIT 32769").fetchall()
        if len(rows)>32768 or sum(len(raw) for _,raw in rows)>32*1024*1024:
            raise ValueError("autonomy_resume_evidence_limit")
        evidence.append([table,digest([tuple(row) for row in rows])])
    # Validate retry journal wherever no permanent/uncertain blocker exists.
    schedules=con.execute("SELECT schedule_id FROM cognitive_autonomy_schedules ORDER BY schedule_id LIMIT 33").fetchall()
    if len(schedules)>scheduler.MAX_SCHEDULES:
        raise ValueError("autonomy_resume_schedule_limit")
    schedule_heads=[]
    for (sid,) in schedules:
        schedule_heads.append([sid,scheduler.schedule_row(con,sid)[0]["schedule_sha256"]])
        from services.fabric import msc_autonomy_retry_backoff as backoff
        try:
            backoff.inspect(con,sid,current)
        except PermissionError as exc:
            if str(exc) not in ("autonomy_dispatch_reconciliation_required","autonomy_attempt_reconciliation_required","autonomy_retry_classification_hold"):
                raise
            blockers.append("retained_schedule_hold")
    material={**({"review_run_inventory":drain["review_run_inventory"]} if drain["review_run_inventory"] is not None else {}),"schema":SCHEMA,"control_revision":control["revision"],"control_sha256":control["control_sha256"],
        "config_sha256":cfg["config_sha256"],"mode_sha256":mode.get("mode_sha256"),"mode":mode["effective_mode"],
        "task_heads_sha256":digest(task_heads),"schedule_heads_sha256":digest(schedule_heads),"evidence_sha256":digest([evidence,schedule_inventory["preview_sha256"]]),
        "unresolved_count":drain["unresolved_count"],"blockers":sorted(set(blockers)),
        "local_resume_ready":not blockers,"native_worker_quiescence_verified":False,
        "external_dispatch_available":False,"execution_allowed":False,"grants_authority":False}
    return {**material,"preview_sha256":digest(material)}

def policy(environ):
    try:
        raw=environ.get(ENV,"[]")
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>64:
            raise ValueError()
        ids=set();tokens=set()
        for r in rows:
            if type(r) is not dict or set(r)!=FIELDS:
                raise ValueError()
            if any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("grant_id","operator")):
                raise ValueError()
            if any(type(r[k]) is not str or not HEX.fullmatch(r[k]) for k in ("token_sha256","preview_sha256")):
                raise ValueError()
            if type(r["expected_revision"]) is not int or not 1<=r["expected_revision"]<admission.MAX_HISTORY:
                raise ValueError()
            if r["grant_id"] in ids or r["token_sha256"] in tokens:
                raise ValueError()
            expiry(r["expires_at"]);ids.add(r["grant_id"]);tokens.add(r["token_sha256"])
        return rows
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise PermissionError("autonomy_resume_policy_invalid") from None

def resume(con,revision,pin,token,now,*,environ=None,include_review_runs=False):
    scheduler.tx(con);current=clock(now)
    if type(revision) is not int or type(pin) is not str or not HEX.fullmatch(pin):
        raise ValueError("autonomy_resume_request_invalid")
    if type(token) is not str or not 32<=len(token)<=512 or any(not 33<=ord(c)<=126 for c in token):
        raise PermissionError("autonomy_resume_grant_required")
    hashed=hashlib.sha256(token.encode("ascii")).hexdigest()
    grants=[g for g in policy(os.environ if environ is None else environ)
            if hmac.compare_digest(g["token_sha256"],hashed) and expiry(g["expires_at"])>current
            and (g["expected_revision"],g["preview_sha256"])==(revision,pin)]
    if len(grants)!=1:
        raise PermissionError("autonomy_resume_grant_denied")
    g=grants[0];prior=admission.load(con);p=preview(con,current,environ=environ,include_review_runs=include_review_runs)
    if (p["control_revision"],p["preview_sha256"])!=(revision,pin) or not p["local_resume_ready"]:
        raise PermissionError("autonomy_resume_readiness_denied")
    material={"schema":admission.SCHEMA,"revision":revision+1,"state":"OPEN","previous_sha256":p["control_sha256"],
        "changed_at":scheduler.stamp(current),"drain_deadline":scheduler.stamp(current),
        "grant_id":g["grant_id"],"operator":g["operator"],"grant_fingerprint":digest(g),
        "grant_expires_at":scheduler.stamp(expiry(g["expires_at"])),"resume_preview_sha256":pin,
        "local_resume_only":True,"native_worker_quiescence_verified":False,"automatic_resume":False,
        "execution_allowed":False,"grants_authority":False}
    r={**material,"control_sha256":digest(material)}
    con.execute("SAVEPOINT autonomy_resume_unit")
    try:
        con.execute("INSERT INTO cognitive_autonomy_admission_controls VALUES(?,?)",(r["revision"],json.dumps(r,sort_keys=True)))
        # Keep the last emergency latch as independent historical evidence.
        if admission.load(con)!=r:
            raise ValueError("autonomy_resume_persistence_invalid")
        if _preview(con,current,prior,environ=environ,include_review_runs=include_review_runs)!=p:
            raise PermissionError("autonomy_resume_drain_changed_during_write")
        if g not in policy(os.environ if environ is None else environ):
            raise PermissionError("autonomy_resume_grant_changed_during_write")
    except BaseException:
        con.execute("ROLLBACK TO autonomy_resume_unit")
        con.execute("RELEASE autonomy_resume_unit")
        raise
    con.execute("RELEASE autonomy_resume_unit")
    return r
