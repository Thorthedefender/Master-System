"""PR37-158: durable local task lifecycle, not an execution engine.

Schedule nominations materialize exactly one queued review task. A local
reservation is bookkeeping only. RUNNING/SUCCEEDED are defined but cannot
be reached by the native review-only lane until an independently authorized
worker and verified completion adapter exist.
"""
from services.fabric.msc_autonomy_atomic import atomic
import json
from types import MappingProxyType
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_approval import ID,HEX,expiry
from services.fabric.msc_autonomy_modes import clock,status
from services.fabric.msc_autonomy_allowlist import ALLOW
from services.fabric import msc_autonomy_scheduler as scheduler

from services.fabric.msc_autonomy_task_receipts import SCHEMA,MAX_RECEIPT,verify as verify_receipt
MAX_TASKS=1024
MAX_EVENTS=64
TERMINAL=frozenset({"SUCCEEDED","FAILED","CANCELLED","EXPIRED"})
LEGAL=MappingProxyType({
    "QUEUED":frozenset({"RESERVED","HELD","CANCELLED","EXPIRED"}),
    "RESERVED":frozenset({"QUEUED","RUNNING","HELD","CANCELLED","EXPIRED"}),
    "RUNNING":frozenset({"HELD","SUCCEEDED","FAILED","CANCELLED","EXPIRED"}),
    "HELD":frozenset({"QUEUED","CANCELLED","EXPIRED"}),
    **{k:frozenset() for k in TERMINAL},
})
NATIVE_REASONS=MappingProxyType({
    ("QUEUED","RESERVED"):frozenset({"review_reservation"}),
    ("QUEUED","HELD"):frozenset({"review_hold","mode_changed","schedule_changed","dispatch_uncertain","retry_classification_hold","dependency_declared"}),
    ("RESERVED","HELD"):frozenset({"review_hold","mode_changed","schedule_changed","dispatch_uncertain","retry_classification_hold","preauthorized_recovery_hold"}),
    ("RESERVED","QUEUED"):frozenset({"reservation_released"}),
    ("HELD","QUEUED"):frozenset({"review_revalidated"}),
    **{(k,"CANCELLED"):frozenset({"operator_cancelled"}) for k in ("QUEUED","RESERVED","HELD")},
    **{(k,"EXPIRED"):frozenset({"schedule_window_expired"}) for k in ("QUEUED","RESERVED","HELD")},
})
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_tasks(
    task_id TEXT PRIMARY KEY, schedule_id TEXT NOT NULL REFERENCES cognitive_autonomy_schedules(schedule_id),
    nomination_sequence INTEGER NOT NULL, revision INTEGER NOT NULL,
    state TEXT NOT NULL, receipt_json TEXT NOT NULL,
    UNIQUE(schedule_id,nomination_sequence));
CREATE TABLE IF NOT EXISTS cognitive_autonomy_task_events(
    task_id TEXT NOT NULL REFERENCES cognitive_autonomy_tasks(task_id),
    revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 64),
    receipt_json TEXT NOT NULL,PRIMARY KEY(task_id,revision));
CREATE INDEX IF NOT EXISTS idx_autonomy_tasks_state ON cognitive_autonomy_tasks(state,task_id);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_dispatch_holds(
    task_id TEXT PRIMARY KEY REFERENCES cognitive_autonomy_tasks(task_id),
    schedule_id TEXT NOT NULL REFERENCES cognitive_autonomy_schedules(schedule_id),
    receipt_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_autonomy_dispatch_holds_schedule ON cognitive_autonomy_dispatch_holds(schedule_id);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_attempts(
    attempt_id TEXT PRIMARY KEY,task_id TEXT NOT NULL REFERENCES cognitive_autonomy_tasks(task_id),
    schedule_id TEXT NOT NULL REFERENCES cognitive_autonomy_schedules(schedule_id),
    generation INTEGER NOT NULL CHECK(generation BETWEEN 1 AND 64),
    receipt_json TEXT NOT NULL,UNIQUE(task_id,generation));
CREATE TABLE IF NOT EXISTS cognitive_autonomy_attempt_acks(
    attempt_id TEXT PRIMARY KEY REFERENCES cognitive_autonomy_attempts(attempt_id),
    receipt_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_autonomy_attempt_schedule ON cognitive_autonomy_attempts(schedule_id,attempt_id);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_retry_classifications(
    attempt_id TEXT PRIMARY KEY REFERENCES cognitive_autonomy_attempts(attempt_id),
    receipt_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_retry_debits(
    schedule_id TEXT NOT NULL REFERENCES cognitive_autonomy_schedules(schedule_id),
    ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 4),
    attempt_id TEXT NOT NULL UNIQUE REFERENCES cognitive_autonomy_attempts(attempt_id),
    receipt_json TEXT NOT NULL,PRIMARY KEY(schedule_id,ordinal));
CREATE TABLE IF NOT EXISTS cognitive_autonomy_replay_reviews(
    idempotency_key TEXT PRIMARY KEY,grant_id TEXT NOT NULL UNIQUE,
    task_id TEXT NOT NULL REFERENCES cognitive_autonomy_tasks(task_id),
    receipt_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_cancellations(
    task_id TEXT PRIMARY KEY REFERENCES cognitive_autonomy_tasks(task_id),
    receipt_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_dependencies(
    child_task_id TEXT PRIMARY KEY REFERENCES cognitive_autonomy_tasks(task_id),
    receipt_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_conflict_locks(
    task_id TEXT PRIMARY KEY REFERENCES cognitive_autonomy_tasks(task_id),
    resource_key TEXT NOT NULL UNIQUE,receipt_json TEXT NOT NULL);"""

def seal(value,key):
    return {**value,key:digest(value)}

def verify(raw,key):
    return verify_receipt(raw,key,max_events=MAX_EVENTS)

def identity(nomination):
    return digest([SCHEMA,nomination["schedule_id"],nomination["sequence"]])

def load(con,task_id):
    row=con.execute("""SELECT schedule_id,nomination_sequence,revision,state,
        CASE WHEN typeof(receipt_json)='text' AND length(CAST(receipt_json AS BLOB))<=? THEN receipt_json END
        FROM cognitive_autonomy_tasks WHERE task_id=?""",(MAX_RECEIPT,task_id)).fetchone()
    if row is None:
        raise PermissionError("autonomy_task_unknown")
    sid,seq,revision,state,raw=row
    task=verify(raw,"task_sha256")
    if (task["task_id"]!=task_id or task_id!=digest([SCHEMA,sid,seq])
        or (task["schedule_id"],task["nomination_sequence"],task["revision"],task["state"])!=(sid,seq,revision,state)
        or state not in LEGAL or type(revision) is not int or not 1<=revision<=MAX_EVENTS
        or any(type(task.get(k)) is not int for k in ("revision","nomination_sequence","config_revision"))
        or task["native_worker_claimed"] is not False or task["actual_outcome_verified"] is not False):
        raise ValueError("autonomy_task_binding_invalid")
    created=expiry(task["created_at"]);deadline=expiry(task["expires_at"])
    nomination=scheduler.historical_nomination(con,sid,seq)
    cfg_row=con.execute("SELECT receipt_json FROM cognitive_autonomy_schedule_config WHERE revision=?",(nomination["config_revision"],)).fetchone()
    if cfg_row is None:
        raise ValueError("autonomy_task_config_missing")
    cfg=scheduler.checked(cfg_row[0],"config_sha256")
    definitions=[d for d in cfg["definitions"] if d["schedule_id"]==sid]
    from datetime import timedelta
    if (nomination.get("nomination_disposition","NOMINATED")!="NOMINATED" or len(definitions)!=1 or not definitions[0]["enabled"] or task["config_revision"]!=nomination["config_revision"]
        or task["config_sha256"]!=cfg["config_sha256"] or task["nomination_sha256"]!=nomination["nomination_sha256"]
        or task["mode_sha256"]!=nomination["mode_sha256"] or any(task[k]!=definitions[0][k] for k in ("owner","project","action"))
        or deadline!=expiry(nomination["nominated_at"])+timedelta(seconds=definitions[0]["interval_seconds"])
        or not expiry(nomination["nominated_at"])<=created<deadline):
        raise ValueError("autonomy_task_nomination_binding_invalid")
    events=con.execute("""SELECT revision,CASE WHEN typeof(receipt_json)='text'
        AND length(CAST(receipt_json AS BLOB))<=? THEN receipt_json END
        FROM cognitive_autonomy_task_events WHERE task_id=? ORDER BY revision LIMIT 65""",(MAX_RECEIPT,task_id)).fetchall()
    if len(events)!=revision:
        raise ValueError("autonomy_task_event_count_invalid")
    prior=None;prev_state=None;at=None;dependency_pin=None
    for expected,(rev,event_raw) in enumerate(events,1):
        e=verify(event_raw,"event_sha256")
        event_at=expiry(e["changed_at"])
        if (rev!=expected or type(e["revision"]) is not int or e["revision"]!=rev or e["task_id"]!=task_id
            or e["nomination_sha256"]!=task["nomination_sha256"]
            or e["previous_event_sha256"]!=prior or e["from_state"]!=prev_state
            or (at is not None and event_at<at)):
            raise ValueError("autonomy_task_event_chain_invalid")
        if rev==1:
            if e["to_state"]!="QUEUED" or e["reason"]!="schedule_nominated" or event_at!=expiry(task["created_at"]):
                raise ValueError("autonomy_task_genesis_invalid")
        elif e["reason"] not in NATIVE_REASONS.get((prev_state,e["to_state"]),()):
            raise ValueError("autonomy_task_transition_invalid")
        if (e["to_state"]=="EXPIRED" and event_at<deadline) or (e["to_state"] in ("QUEUED","RESERVED") and event_at>=deadline) or (rev==MAX_EVENTS and e["to_state"] not in TERMINAL):
            raise ValueError("autonomy_task_event_deadline_or_budget_invalid")
        if e["reason"]=="dependency_declared":
            from services.fabric.msc_plan_approval import HEX
            if rev!=2 or dependency_pin is not None or type(e.get("dependency_sha256")) is not str or not HEX.fullmatch(e["dependency_sha256"]):
                raise ValueError("autonomy_dependency_event_invalid")
            dependency_pin=e["dependency_sha256"]
        elif "dependency_sha256" in e:
            raise ValueError("autonomy_dependency_event_unexpected")
        if e["reason"]=="preauthorized_recovery_hold":
            from services.fabric.msc_plan_approval import HEX
            if type(e.get("recovery_grant_sha256")) is not str or not HEX.fullmatch(e["recovery_grant_sha256"]):
                raise ValueError("autonomy_recovery_event_pin_invalid")
        elif "recovery_grant_sha256" in e:
            raise ValueError("autonomy_recovery_event_pin_unexpected")
        prior=e["event_sha256"];prev_state=e["to_state"];at=event_at
    if (prior!=task["last_event_sha256"] or prev_state!=state or e["changed_at"]!=task["changed_at"]
        or e["reason"]!=task["reason"]):
        raise ValueError("autonomy_task_head_invalid")
    if task.get("dependency_sha256")!=dependency_pin:
        raise ValueError("autonomy_dependency_task_pin_invalid")
    return task

def at_revision(con,tid,revision):
    """Reconstruct a validated historical task pin from immutable lifecycle events."""
    task=load(con,tid)
    if type(revision) is not int or not 1<=revision<=task["revision"]:
        raise ValueError("autonomy_task_historical_revision_invalid")
    material={k:v for k,v in task.items() if k not in ("task_sha256","revision","state","reason","changed_at","last_event_sha256","dependency_sha256")}
    for (raw,) in con.execute("""SELECT CASE WHEN typeof(receipt_json)='text'
            AND length(CAST(receipt_json AS BLOB))<=? THEN receipt_json END
            FROM cognitive_autonomy_task_events WHERE task_id=? AND revision<=? ORDER BY revision""",(MAX_RECEIPT,tid,revision)):
        e=verify(raw,"event_sha256")
        if "dependency_sha256" in e:
            material["dependency_sha256"]=e["dependency_sha256"]
        material.update(revision=e["revision"],state=e["to_state"],reason=e["reason"],changed_at=e["changed_at"],last_event_sha256=e["event_sha256"])
    if material.get("revision")!=revision:
        raise ValueError("autonomy_task_historical_event_missing")
    return seal(material,"task_sha256")

def event(task,revision,target,reason,now,previous,*,dependency_sha256=None,recovery_grant_sha256=None):
    material={"schema":SCHEMA,"task_id":task["task_id"],"nomination_sha256":task["nomination_sha256"],
        "revision":revision,"from_state":task["state"] if previous else None,"to_state":target,
        "reason":reason,"changed_at":scheduler.stamp(now),"previous_event_sha256":previous,
        "execution_allowed":False,"grants_authority":False}
    if dependency_sha256 is not None:
        material["dependency_sha256"]=dependency_sha256
    if recovery_grant_sha256 is not None:
        material["recovery_grant_sha256"]=recovery_grant_sha256
    return seal(material,"event_sha256")

def persist_event(con,e):
    con.execute("INSERT INTO cognitive_autonomy_task_events VALUES(?,?,?)",
                (e["task_id"],e["revision"],json.dumps(e,sort_keys=True)))

@atomic
def materialize(con,nomination,now,*,environ=None):
    """Use the current persisted nomination, never caller-invented task work."""
    scheduler.tx(con);current=clock(now)
    sid=nomination["schedule_id"]
    row=scheduler.schedule_row(con,sid)
    if (row is None or nomination.get("schema")!=scheduler.SCHEMA
        or nomination.get("nomination_sha256")!=digest({k:v for k,v in nomination.items() if k!="nomination_sha256"})
        or nomination.get("worker_claimed") is not False or nomination.get("dispatch_performed") is not False):
        raise PermissionError("autonomy_task_nomination_invalid")
    if nomination.get("nomination_disposition","NOMINATED")!="NOMINATED":
        raise PermissionError("autonomy_task_missed_slot_skipped")
    if scheduler.historical_nomination(con,sid,nomination["sequence"])!=nomination:
        raise PermissionError("autonomy_task_nomination_invalid")
    r,last=row;tid=identity(nomination)
    existing=con.execute("SELECT 1 FROM cognitive_autonomy_tasks WHERE task_id=?",(tid,)).fetchone()
    if existing:
        saved=load(con,tid)
        if current<expiry(saved["changed_at"]):
            raise PermissionError("autonomy_task_clock_regressed")
        if saved["nomination_sha256"]!=nomination["nomination_sha256"]:
            raise ValueError("autonomy_task_nomination_changed")
        return saved
    if last!=nomination:
        raise PermissionError("autonomy_task_nomination_superseded")
    cfg=scheduler.config(con)
    if not r["definition"]["enabled"]:
        raise PermissionError("autonomy_task_schedule_disabled")
    if cfg["revision"]!=r["config_revision"] or cfg["config_sha256"]!=r["config_sha256"]:
        raise PermissionError("autonomy_task_nomination_revision_changed")
    # Explicit runtime policy must still match the nomination before materialization.
    # Legacy internal callers without an environment create bookkeeping only.
    if environ is not None:
        mode=status(con,environ=environ,now=current)
        if (cfg.get("policy_sha256")!=digest(scheduler.policy(environ)) or mode.get("mode_sha256")!=nomination["mode_sha256"]
            or r["definition"]["action"] not in ALLOW[mode["effective_mode"]]):
            raise PermissionError("autonomy_task_policy_changed")
    from services.fabric import msc_autonomy_pause as admission
    admission.require_open(con)
    control=admission.load(con)
    # A config edit between nomination and materialization must never extend
    # or reinterpret the prior nomination's immutable time window.
    from datetime import timedelta
    expected_due=expiry(nomination["nominated_at"])+timedelta(seconds=r["definition"]["interval_seconds"])
    if (nomination["config_revision"]!=r["config_revision"] or expected_due!=expiry(r["next_due"])
        or ("expires_at" in nomination and expiry(nomination["expires_at"])!=expected_due)):
        raise PermissionError("autonomy_task_nomination_revision_changed")
    from services.fabric import msc_autonomy_maintenance_windows as windows
    windows.require_allowed(r["definition"],current)
    if r["definition"].get("idle_only") is True:
        from services.fabric import msc_autonomy_idle_catalog as idle
        if idle.require_idle(con,r["definition"],current,environ=environ)!=nomination.get("idle_catalog"):
            raise PermissionError("autonomy_idle_nomination_grant_changed")
    require_no_dispatch_hold(con,sid)
    require_no_pending_attempt(con,sid)
    require_retry_admission(con,sid,current)
    if con.execute("SELECT COUNT(*) FROM cognitive_autonomy_tasks").fetchone()[0]>=MAX_TASKS:
        raise PermissionError("autonomy_task_registry_capacity")
    if not expiry(nomination["nominated_at"])<=current<expiry(r["next_due"]):
        raise PermissionError("autonomy_task_nomination_window_invalid")
    definition=r["definition"]
    task={"schema":SCHEMA,"task_id":tid,"schedule_id":sid,"nomination_sequence":nomination["sequence"],
        "nomination_sha256":nomination["nomination_sha256"],"owner":definition["owner"],
        "project":definition["project"],"action":definition["action"],
        "config_revision":r["config_revision"],"config_sha256":r["config_sha256"],
        "mode_sha256":nomination["mode_sha256"],"created_at":scheduler.stamp(current),
        "expires_at":r["next_due"],"native_worker_claimed":False,"actual_outcome_verified":False,
        "execution_allowed":False,"grants_authority":False}
    e=event(task,1,"QUEUED","schedule_nominated",current,None)
    task=seal({**task,"revision":1,"state":"QUEUED","reason":e["reason"],"changed_at":e["changed_at"],
        "last_event_sha256":e["event_sha256"]},"task_sha256")
    con.execute("INSERT INTO cognitive_autonomy_tasks VALUES(?,?,?,?,?,?)",
        (tid,sid,nomination["sequence"],1,"QUEUED",json.dumps(task,sort_keys=True)))
    persist_event(con,e)
    if load(con,tid)!=task:
        raise ValueError("autonomy_task_materialization_readback")
    admission.require_open(con)
    if admission.load(con)!=control or scheduler.config(con)!=cfg or scheduler.schedule_row(con,sid)!=row or scheduler.historical_nomination(con,sid,nomination["sequence"])!=nomination:
        raise PermissionError("autonomy_task_materialization_fence_changed")
    if environ is not None and (cfg.get("policy_sha256")!=digest(scheduler.policy(environ))
        or status(con,environ=environ,now=current)!=mode):
        raise PermissionError("autonomy_task_policy_changed_during_materialization")
    return task

def require_no_dispatch_hold(con,sid):
    if con.execute("SELECT 1 FROM cognitive_autonomy_dispatch_holds WHERE schedule_id=? LIMIT 1",(sid,)).fetchone():
        raise PermissionError("autonomy_dispatch_reconciliation_required")
    # A lost hold row cannot clear a schedule whose retained task event records uncertainty.
    if con.execute("""SELECT 1 FROM cognitive_autonomy_task_events e JOIN cognitive_autonomy_tasks t ON t.task_id=e.task_id
        WHERE t.schedule_id=? AND json_extract(e.receipt_json,'$.reason')='dispatch_uncertain' LIMIT 1""",(sid,)).fetchone():
        raise PermissionError("autonomy_dispatch_reconciliation_required")

def require_no_pending_attempt(con,sid):
    # Row existence alone cannot establish a valid acknowledgment.
    from services.fabric import msc_autonomy_attempts as attempts
    rows=con.execute("""SELECT a.attempt_id,a.task_id,a.generation,a.receipt_json,k.receipt_json
        FROM cognitive_autonomy_attempts a LEFT JOIN cognitive_autonomy_attempt_acks k
        ON a.attempt_id=k.attempt_id WHERE a.schedule_id=? ORDER BY a.attempt_id LIMIT ?""",
        (sid,MAX_TASKS*attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(rows)>MAX_TASKS*attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_attempt_registry_limit")
    # A cancelled attempt cannot disappear from admission checks merely
    # because its pending row was removed. Legacy terminal states stay fenced.
    from services.fabric import msc_autonomy_cancellation as cancellation
    cancelled=con.execute("""SELECT task_id FROM cognitive_autonomy_tasks
        WHERE schedule_id=? AND state='CANCELLED' ORDER BY task_id LIMIT ?""",(sid,MAX_TASKS+1)).fetchall()
    if len(cancelled)>MAX_TASKS:
        raise ValueError("autonomy_cancellation_registry_limit")
    for (tid,) in cancelled:
        fence=cancellation.status(con,tid)
        if fence["reconciliation_required"]:
            raise PermissionError("autonomy_attempt_reconciliation_required")
    # A permanent-failure event remains a schedule fence even if its attempt
    # and classification were lost. No new nomination can bypass that history.
    if con.execute("""SELECT 1 FROM cognitive_autonomy_task_events e JOIN cognitive_autonomy_tasks t ON t.task_id=e.task_id
        WHERE t.schedule_id=? AND json_extract(e.receipt_json,'$.reason')='retry_classification_hold' LIMIT 1""",(sid,)).fetchone():
        raise PermissionError("autonomy_retry_classification_hold")
    transient=[]
    for aid,tid,generation,raw,ack_raw in rows:
        pair=attempts.load(con,aid)
        start=pair["start"]
        if (start["attempt_id"],start["task_id"],start["schedule_id"],start["generation"])!=(aid,tid,sid,generation) or aid!=attempts.identity(tid,generation) or start["phase"]!="STARTED" or start["reason"]!="local_review_started":
            raise ValueError("autonomy_attempt_binding_invalid")
        if ack_raw is None:
            raise PermissionError("autonomy_attempt_reconciliation_required")
        ack=pair["ack"]
        if (ack["attempt_id"]!=aid or ack["start_sha256"]!=start["receipt_sha256"]
            or ack["phase"]!="ACKNOWLEDGED" or ack["reason"] not in attempts.ACKS
            or expiry(ack["recorded_at"])<expiry(start["recorded_at"])):
            raise ValueError("autonomy_attempt_ack_binding_invalid")
        if ack["reason"]=="local_failure_classified":
            from services.fabric import msc_autonomy_retry_classification as retry
            classification=retry.load(con,start,ack)
            if classification["disposition"]!="LOCAL_TRANSIENT":
                raise PermissionError("autonomy_retry_classification_hold")
            transient.append(classification)
            continue
        if ack["reason"] in ("dispatch_uncertain","lease_expired"):
            raise PermissionError("autonomy_attempt_reconciliation_required")
        if ack["hold_sha256"] is not None:
            raise ValueError("autonomy_attempt_unexpected_hold")
    return transient

def require_retry_admission(con,sid,now):
    from services.fabric import msc_autonomy_retry_classification as retry
    retry.require_retry_admission(con,sid,now)

def require_current(con,task,now,environ,*,new_work=True):
    from services.fabric import msc_autonomy_task_expiry as deadline
    deadline.require_live(task,now)
    require_no_dispatch_hold(con,task["schedule_id"])
    cfg=scheduler.config(con)
    desired=scheduler.policy(environ)
    mode=status(con,environ=environ,now=now)
    if (cfg.get("policy_sha256")!=digest(desired) or cfg["revision"]!=task["config_revision"]
        or cfg["config_sha256"]!=task["config_sha256"] or mode.get("mode_sha256")!=task["mode_sha256"]
        or task["action"] not in ALLOW[mode["effective_mode"]]):
        raise PermissionError("autonomy_task_policy_changed")
    match=[r for r in desired if r["schedule_id"]==task["schedule_id"] and r["owner"]==task["owner"]
        and r["project"]==task["project"] and r["action"]==task["action"] and r["enabled"]]
    if len(match)!=1 or now>=expiry(task["expires_at"]):
        raise PermissionError("autonomy_task_schedule_expired_or_disabled")
    from services.fabric import msc_autonomy_maintenance_windows as windows
    if new_work:
        windows.require_allowed(match[0],now)
        if match[0].get("idle_only") is True:
            from services.fabric import msc_autonomy_idle_catalog as idle
            receipt=idle.require_idle(con,match[0],now,environ=environ,exclude_task_id=task["task_id"])
            nomination=scheduler.historical_nomination(con,task["schedule_id"],task["nomination_sequence"])
            if nomination["nomination_sha256"]!=task["nomination_sha256"] or nomination.get("idle_catalog")!=receipt:
                raise PermissionError("autonomy_idle_nomination_grant_changed")

@atomic
def transition(con,task_id,expected_revision,expected_task_sha256,target,reason,now,*,environ=None,dependency_sha256=None,recovery_grant_sha256=None):
    scheduler.tx(con);current=clock(now);task=load(con,task_id)
    if (type(expected_revision) is not int or expected_revision!=task["revision"]
        or expected_task_sha256!=task["task_sha256"]):
        raise PermissionError("autonomy_task_revision_changed")
    state=task["state"]
    control=None
    if target=="RESERVED" or reason=="review_revalidated":
        from services.fabric import msc_autonomy_pause as admission
        control=admission.load(con)
    if target in ("RESERVED","QUEUED"):
        from services.fabric import msc_autonomy_cancellation as cancellation
        cancellation.require_not_cancelled(con,task)
    if type(target) is not str or target not in LEGAL[state]:
        raise PermissionError("autonomy_task_illegal_transition")
    if type(reason) is not str or reason not in NATIVE_REASONS.get((state,target),()):
        raise PermissionError("autonomy_task_native_transition_unavailable")
    if (reason=="preauthorized_recovery_hold")!=(recovery_grant_sha256 is not None):
        raise PermissionError("autonomy_recovery_grant_pin_required")
    if recovery_grant_sha256 is not None:
        from services.fabric.msc_plan_approval import HEX
        if type(recovery_grant_sha256) is not str or not HEX.fullmatch(recovery_grant_sha256):
            raise ValueError("autonomy_recovery_grant_pin_invalid")
    if (reason=="dependency_declared")!=(dependency_sha256 is not None):
        raise PermissionError("autonomy_dependency_declaration_required")
    if reason=="dependency_declared" and (task["revision"]!=1 or task.get("dependency_sha256") is not None):
        raise PermissionError("autonomy_dependency_declaration_stale")
    if current<expiry(task["changed_at"]):
        raise PermissionError("autonomy_task_clock_regressed")
    if target=="EXPIRED" and current<expiry(task["expires_at"]):
        raise PermissionError("autonomy_task_not_expired")
    if target in ("RESERVED","QUEUED"):
        # The retained event chain independently fences this task even if its hold row disappears.
        for (raw,) in con.execute("""SELECT CASE WHEN typeof(receipt_json)='text'
                AND length(CAST(receipt_json AS BLOB))<=? THEN receipt_json END
                FROM cognitive_autonomy_task_events WHERE task_id=?""",(MAX_RECEIPT,task_id)):
            if verify(raw,"event_sha256")["reason"] in ("dispatch_uncertain","retry_classification_hold"):
                raise PermissionError("autonomy_dispatch_reconciliation_required")
        require_no_pending_attempt(con,task["schedule_id"])
        require_current(con,task,current,environ,new_work=reason!="reservation_released")
        if target=="RESERVED" or reason=="review_revalidated":
            from services.fabric import msc_autonomy_pause as admission
            admission.require_open(con)
            from services.fabric import msc_autonomy_dependencies as dependencies
            dependencies.require_satisfied(con,task,current)
        if target=="RESERVED":
            from services.fabric import msc_autonomy_task_fairness as fairness
            fairness.require_capacity(con,task,now=current)
            require_retry_admission(con,task["schedule_id"],current)
            from services.fabric import msc_autonomy_conflict_locks as conflicts
            conflicts.require_available(con,task)
    rev=task["revision"]+1
    # Preserve one final transition slot even if a local reservation oscillates.
    if rev>MAX_EVENTS or (rev==MAX_EVENTS and target not in TERMINAL):
        raise PermissionError("autonomy_task_event_budget")
    e=event(task,rev,target,reason,current,task["last_event_sha256"],dependency_sha256=dependency_sha256,recovery_grant_sha256=recovery_grant_sha256)
    new=seal({**{k:v for k,v in task.items() if k!="task_sha256"},**({"dependency_sha256":dependency_sha256} if dependency_sha256 is not None else {}),"revision":rev,"state":target,
        "reason":reason,"changed_at":e["changed_at"],"last_event_sha256":e["event_sha256"]},"task_sha256")
    if con.execute("UPDATE cognitive_autonomy_tasks SET revision=?,state=?,receipt_json=? WHERE task_id=? AND revision=? AND receipt_json=?",
        (rev,target,json.dumps(new,sort_keys=True),task_id,expected_revision,json.dumps(task,sort_keys=True))).rowcount!=1:
        raise PermissionError("autonomy_task_revision_changed")
    persist_event(con,e)
    from services.fabric import msc_autonomy_conflict_locks as conflicts
    if target=="RESERVED":
        conflicts.acquire(con,new,current)
    elif state=="RESERVED":
        conflicts.settle(con,task,new,reason)
    if target=="CANCELLED":
        from services.fabric import msc_autonomy_cancellation as cancellation
        cancellation.record_transition(con,task,new,current)
    if load(con,task_id)!=new:
        raise ValueError("autonomy_task_transition_readback")
    if target in ("RESERVED","QUEUED"):
        cancellation.require_not_cancelled(con,new)
        require_no_pending_attempt(con,new["schedule_id"])
        require_current(con,new,current,environ,new_work=reason!="reservation_released")
        if target=="RESERVED" or reason=="review_revalidated":
            admission.require_open(con)
            if admission.load(con)!=control:
                raise PermissionError("autonomy_task_transition_admission_changed")
            dependencies.require_satisfied(con,new,current)
        if target=="RESERVED":
            conflicts.require_fenced(con,new)
    return new
