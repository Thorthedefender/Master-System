"""PR37-180: opt-in catalog selection; no generated objectives or worker dispatch."""
import json
import os
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_approval import unique,ID,HEX,expiry
from services.fabric.msc_autonomy_modes import clock,status
from services.fabric.msc_autonomy_allowlist import OBSERVE,ALLOW

ENV="MSC_MASTER_AUTONOMY_IDLE_CATALOG"
SCHEMA="MSC-AUTONOMY-IDLE-CATALOG-1.0"
FIELDS={"grant_id","schedule_id","owner","definition_sha256","expires_at"}

def policy(environ=None):
    raw=(os.environ if environ is None else environ).get(ENV,"[]")
    try:
        if type(raw) is not str or len(raw)>32768:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>32:
            raise ValueError()
        ids=set();schedules=set()
        for r in rows:
            if type(r) is not dict or set(r)!=FIELDS or any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("grant_id","schedule_id","owner")):
                raise ValueError()
            if type(r["definition_sha256"]) is not str or not HEX.fullmatch(r["definition_sha256"]) or r["grant_id"] in ids or r["schedule_id"] in schedules:
                raise ValueError()
            expiry(r["expires_at"]);ids.add(r["grant_id"]);schedules.add(r["schedule_id"])
        return rows
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise PermissionError("autonomy_idle_catalog_invalid") from None

def grant(definition,now,*,environ=None):
    current=clock(now)
    if definition.get("idle_only") is not True or not definition["enabled"] or definition["action"] not in OBSERVE:
        raise PermissionError("autonomy_idle_definition_denied")
    matches=[g for g in policy(environ) if (g["schedule_id"],g["owner"],g["definition_sha256"])==
        (definition["schedule_id"],definition["owner"],digest(definition)) and current<expiry(g["expires_at"])]
    if len(matches)!=1:
        raise PermissionError("autonomy_idle_catalog_grant_denied")
    return matches[0]

def require_idle(con,definition,now,*,environ=None,exclude_task_id=None,check_due=True):
    from services.fabric import msc_autonomy_scheduler as scheduler
    from services.fabric import msc_autonomy_tasks as tasks
    from services.fabric import msc_autonomy_pause as admission
    from services.fabric import msc_autonomy_maintenance_windows as windows
    scheduler.tx(con);current=clock(now);admission.require_open(con)
    control=admission.load(con)
    g=grant(definition,current,environ=environ)
    cfg=scheduler.config(con);desired=scheduler.policy(environ)
    if cfg.get("policy_sha256")!=digest(desired) or definition not in desired:
        raise PermissionError("autonomy_idle_config_stale")
    mode=status(con,environ=environ,now=current)
    if definition["action"] not in ALLOW[mode["effective_mode"]]:
        raise PermissionError("autonomy_idle_mode_denied")
    windows.require_allowed(definition,current)
    # A retained ordinary task, unresolved reservation/effect, or active
    # review run prevents idle admission, including expired unreconciled work.
    rows=con.execute("SELECT task_id FROM cognitive_autonomy_tasks ORDER BY task_id LIMIT ?",(tasks.MAX_TASKS+1,)).fetchall()
    if len(rows)>tasks.MAX_TASKS:
        raise ValueError("autonomy_idle_task_registry_limit")
    excluded=False
    for (tid,) in rows:
        task=tasks.load(con,tid)
        if current<expiry(task["changed_at"]):
            raise PermissionError("autonomy_idle_clock_regressed")
        if task["state"]=="CANCELLED":
            from services.fabric import msc_autonomy_cancellation as cancellation
            if cancellation.status(con,tid)["reconciliation_required"]:
                raise PermissionError("autonomy_idle_unresolved_work")
        if tid==exclude_task_id:
            if (task["state"] in tasks.TERMINAL or (task["schedule_id"],task["owner"],task["project"],task["action"])!=
                (definition["schedule_id"],definition["owner"],definition["project"],definition["action"])):
                raise PermissionError("autonomy_idle_exclusion_invalid")
            excluded=True
            continue
        if task["state"] not in tasks.TERMINAL:
            raise PermissionError("autonomy_idle_work_present")
    if exclude_task_id is not None and not excluded:
        raise PermissionError("autonomy_idle_exclusion_invalid")
    # Orphaned evidence is unresolved work, even if foreign keys were disabled
    # by a legacy writer. Isolated fixtures need not install lease/run tables.
    pairs=(("cognitive_autonomy_task_events","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_attempts","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_attempt_acks","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_retry_classifications","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_retry_debits","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_cancellations","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_dependencies","child_task_id","cognitive_autonomy_tasks","task_id"))
    for table,key,parent,parent_key in pairs:
        if con.execute(f"SELECT 1 FROM {table} e LEFT JOIN {parent} p ON e.{key}=p.{parent_key} WHERE p.{parent_key} IS NULL LIMIT 1").fetchone():
            raise PermissionError("autonomy_idle_orphan_evidence")
    for table in ("cognitive_autonomy_conflict_locks","cognitive_autonomy_dispatch_holds"):
        if con.execute("SELECT 1 FROM "+table+" WHERE task_id!=? LIMIT 1",(exclude_task_id or "",)).fetchone():
            raise PermissionError("autonomy_idle_unresolved_work")
    if con.execute("""SELECT 1 FROM cognitive_autonomy_attempts a LEFT JOIN cognitive_autonomy_attempt_acks k
        ON a.attempt_id=k.attempt_id WHERE k.attempt_id IS NULL AND a.task_id!=? LIMIT 1""",(exclude_task_id or "",)).fetchone():
        raise PermissionError("autonomy_idle_unresolved_work")
    if con.execute("""SELECT 1 FROM cognitive_autonomy_task_events
        WHERE json_extract(receipt_json,'$.reason') IN ('dispatch_uncertain','retry_classification_hold') LIMIT 1""").fetchone():
        raise PermissionError("autonomy_idle_unresolved_work")
    from services.fabric import msc_autonomy_runs as runs
    run_inventory=runs.stop_inventory(con,current)
    if run_inventory["active_count"]:
        raise PermissionError("autonomy_idle_active_run")
    if check_due:
        for other in desired:
            if not other["enabled"] or other.get("idle_only") is True or other["action"] not in ALLOW[mode["effective_mode"]]:
                continue
            row=scheduler.schedule_row(con,other["schedule_id"])
            if row is None:
                raise PermissionError("autonomy_idle_schedule_missing")
            if row[0]["config_sha256"]!=cfg["config_sha256"] or row[0]["definition"]!=other:
                raise ValueError("autonomy_idle_schedule_binding_invalid")
            last=row[1]
            if (last and last.get("nomination_disposition","NOMINATED")=="NOMINATED"
                and last["config_revision"]==cfg["revision"] and current<expiry(row[0]["next_due"])
                and not con.execute("SELECT 1 FROM cognitive_autonomy_tasks WHERE task_id=?",(tasks.identity(last),)).fetchone()):
                raise PermissionError("autonomy_idle_ordinary_nomination_pending")
            if current>=expiry(row[0]["next_due"]) and windows.assess(other,current)["allowed"]:
                raise PermissionError("autonomy_idle_ordinary_due_work")
    scheduler.preview(con,environ=environ)
    admission.require_open(con)
    if runs.stop_inventory(con,current)!=run_inventory or (not definition["enabled"] or grant(definition,current,environ=environ)!=g
        or admission.load(con)!=control or scheduler.config(con)!=cfg
        or scheduler.policy(environ)!=desired or status(con,environ=environ,now=current)!=mode):
        raise PermissionError("autonomy_idle_admission_changed")
    return {"schema":SCHEMA,"grant_id":g["grant_id"],"grant_sha256":digest(g),"grant_expires_at":g["expires_at"],
        "definition_sha256":digest(definition),"mode_sha256":mode["mode_sha256"],"execution_allowed":False,"grants_authority":False}

def preview(con,now,*,environ=None):
    from services.fabric import msc_autonomy_scheduler as scheduler
    from services.fabric import msc_autonomy_tasks as tasks
    from services.fabric import msc_autonomy_conflict_locks as conflicts
    scheduler.tx(con);current=clock(now)
    cfg=scheduler.config(con);desired=scheduler.policy(environ)
    policy(environ)
    if cfg.get("policy_sha256")!=digest(desired):
        raise PermissionError("scheduler_config_stale")
    candidates=[];blocked=[]
    for d in desired:
        if d.get("idle_only") is not True or not d["enabled"]:
            continue
        row=scheduler.schedule_row(con,d["schedule_id"])
        if row is None:
            raise ValueError("autonomy_idle_schedule_missing")
        r,_=row
        if current<expiry(r["next_due"]):
            continue
        try:
            receipt=require_idle(con,d,current,environ=environ)
            tasks.require_no_pending_attempt(con,d["schedule_id"])
            tasks.require_retry_admission(con,d["schedule_id"],current)
            conflicts.require_available(con,d)
        except PermissionError as exc:
            blocked.append({"schedule_id":d["schedule_id"],"reason":str(exc)});continue
        candidates.append({"schedule_id":d["schedule_id"],"config_revision":cfg["revision"],
            "schedule_sha256":r["schedule_sha256"],"due_at":r["next_due"],"catalog_receipt":receipt})
    candidates.sort(key=lambda r:(r["due_at"],r["schedule_id"]))
    material={"schema":SCHEMA,"selected":candidates[0] if candidates else None,"candidate_count":len(candidates),
        "blocked":blocked,"selection_only":True,"generated_objectives":0,"execution_allowed":False,"grants_authority":False}
    return {**material,"preview_sha256":digest(material)}
