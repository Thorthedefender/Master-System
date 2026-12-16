"""PR37-155: durable, server-configured schedule registry.

Nominations are local bookkeeping, never a worker claim or a dispatch.
Only the trusted internal coordinator may reconcile operator environment policy.
"""
import json
import os
from datetime import timedelta
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_approval import unique,ID,expiry
from services.fabric.msc_autonomy_modes import clock,status as mode_status
from services.fabric.msc_autonomy_allowlist import ACTIONS,ALLOW
from services.fabric import msc_autonomy_cadence as cadence
from services.fabric import msc_autonomy_pause as admission

SCHEMA="MSC-AUTONOMY-SCHEDULER-1.0"
ENV="MSC_MASTER_AUTONOMY_SCHEDULES"
MAX_SCHEDULES=32
MAX_REVISIONS=256
MIN_INTERVAL=cadence.MIN_INTERVAL
MAX_INTERVAL=cadence.MAX_INTERVAL
FIELDS={"schedule_id","owner","project","action","interval_seconds","enabled"}
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_schedule_config(
    revision INTEGER PRIMARY KEY CHECK(revision BETWEEN 1 AND 256),
    receipt_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_schedules(
    schedule_id TEXT PRIMARY KEY, owner TEXT NOT NULL, job_key TEXT NOT NULL UNIQUE,
    config_revision INTEGER NOT NULL REFERENCES cognitive_autonomy_schedule_config(revision),
    next_due TEXT NOT NULL, last_nomination_json TEXT, receipt_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_autonomy_schedule_due
    ON cognitive_autonomy_schedules(next_due,schedule_id);""" + admission.DDL

def stamp(now):
    return clock(now).isoformat(timespec="microseconds")

def seal(r,key):
    return {**r,key:digest(r)}

def checked(raw,key):
    r=json.loads(raw)
    if (type(r) is not dict or r.get("schema")!=SCHEMA
        or r.get(key)!=digest({k:v for k,v in r.items() if k!=key})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False):
        raise ValueError("scheduler_receipt_invalid")
    return r

def validate_rows(rows):
    if type(rows) is not list or len(rows)>MAX_SCHEDULES:
        raise ValueError("scheduler_policy_size_invalid")
    ids=set(); jobs=set()
    for r in rows:
        if type(r) is not dict or set(r)!=FIELDS:
            raise ValueError("scheduler_definition_invalid")
        if any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("schedule_id","owner")):
            raise ValueError("scheduler_identity_invalid")
        if (r["project"]!="legacy-shared" or type(r["action"]) is not str or r["action"] not in ACTIONS
            or type(r["enabled"]) is not bool or type(r["interval_seconds"]) is not int
            or not MIN_INTERVAL<=r["interval_seconds"]<=MAX_INTERVAL):
            raise ValueError("scheduler_definition_invalid")
        job=job_key(r)
        if r["schedule_id"] in ids or job in jobs:
            raise ValueError("scheduler_duplicate_identity_or_job")
        ids.add(r["schedule_id"]);jobs.add(job)
    cadence.assess(rows)
    return sorted(rows,key=lambda r:r["schedule_id"])

def job_key(r):
    return digest([r["project"],r["action"]])

def policy(environ=None):
    raw=(os.environ if environ is None else environ).get(ENV)
    try:
        if type(raw) is not str or len(raw)>32768:
            raise ValueError()
        return validate_rows(json.loads(raw,object_pairs_hook=unique))
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise PermissionError("scheduler_policy_unavailable") from None

def tx(con):
    if not con.in_transaction:
        raise RuntimeError("scheduler_transaction_required")

def config(con):
    previous={"revision":0,"config_sha256":digest([SCHEMA,"genesis"]),"definitions":[]}
    rows=con.execute("SELECT revision,receipt_json FROM cognitive_autonomy_schedule_config ORDER BY revision LIMIT 257").fetchall()
    if len(rows)>MAX_REVISIONS:
        raise ValueError("scheduler_config_history_limit")
    for seq,raw in rows:
        r=checked(raw,"config_sha256")
        if (seq!=previous["revision"]+1 or r["revision"]!=seq or r["previous_sha256"]!=previous["config_sha256"]
            or r["definitions"]!=validate_rows(r["definitions"]) or r["policy_sha256"]!=digest(r["definitions"])):
            raise ValueError("scheduler_config_chain_invalid")
        expiry(r["changed_at"])
        previous=r
    return previous

def schedule_row(con,sid):
    row=con.execute("SELECT owner,job_key,config_revision,next_due,last_nomination_json,receipt_json FROM cognitive_autonomy_schedules WHERE schedule_id=?",(sid,)).fetchone()
    if row is None:
        return None
    owner,job,revision,due,last_raw,raw=row
    r=checked(raw,"schedule_sha256")
    if (r["definition"]["schedule_id"]!=sid or r["definition"]["owner"]!=owner or job_key(r["definition"])!=job
        or r["config_revision"]!=revision or validate_rows([r["definition"]])!=[r["definition"]]
        or r["next_due"]!=due):
        raise ValueError("scheduler_row_binding_invalid")
    expiry(due)
    last=checked(last_raw,"nomination_sha256") if last_raw is not None else None
    if last is not None:
        if (last["schedule_id"]!=sid or last["owner"]!=owner or last["job_key"]!=job
            or last["sequence"]!=r["nomination_count"] or r["last_nomination_sha256"]!=last["nomination_sha256"]
            or last["worker_claimed"] is not False or last["dispatch_performed"] is not False
            or expiry(last["nominated_at"])>=expiry(due)):
            raise ValueError("scheduler_nomination_binding_invalid")
    elif r["nomination_count"]!=0 or r["last_nomination_sha256"] is not None:
        raise ValueError("scheduler_nomination_missing")
    return r,last

def preview(con,*,environ=None):
    desired=policy(environ);old=config(con)
    ids=[r[0] for r in con.execute("SELECT schedule_id FROM cognitive_autonomy_schedules ORDER BY schedule_id LIMIT 33")]
    by_id={r["schedule_id"]:r for r in desired}
    if len(ids)>MAX_SCHEDULES or len(set(ids)|set(by_id))>MAX_SCHEDULES:
        raise PermissionError("scheduler_registry_capacity")
    rows=[];changes=[];jobs={}
    for sid in sorted(set(ids)|set(by_id)):
        prior=schedule_row(con,sid)
        before=prior[0]["definition"] if prior else None
        after=by_id.get(sid)
        if before is not None and after is not None and (before["owner"],job_key(before))!=(after["owner"],job_key(after)):
            raise PermissionError("scheduler_owner_or_job_changed")
        effective=after or {**before,"enabled":False}
        key=job_key(effective)
        if key in jobs:
            raise PermissionError("scheduler_duplicate_job")
        jobs[key]=sid
        rows.append([sid,prior[0]["schedule_sha256"] if prior else None])
        change="add" if before is None else "remove_disable" if after is None else "unchanged" if before==after else "update"
        changes.append({"schedule_id":sid,"change":change,"previous_enabled":before["enabled"] if before else None,
            "next_enabled":effective["enabled"],"previous_interval_seconds":before["interval_seconds"] if before else None,
            "next_interval_seconds":effective["interval_seconds"],
            "existing_due_time_preserved_if_unchanged":change=="unchanged"})
    result={"schema":SCHEMA,"config_revision":old["revision"],"config_sha256":old["config_sha256"],
        "desired_policy_sha256":digest(desired),"registry_sha256":digest(rows),"changes":changes,
        "cadence":cadence.assess(desired),"execution_allowed":False,"grants_authority":False}
    return seal(result,"preview_sha256")

def reconcile(con,expected_revision,now,*,environ=None,expected_preview_sha256=None):
    """Apply only exact server policy; caller cannot supply schedules or owner."""
    tx(con); current=clock(now); desired=policy(environ); old=config(con)
    impact=preview(con,environ=environ)
    if impact["desired_policy_sha256"]!=digest(desired):
        raise PermissionError("scheduler_policy_changed_during_preview")
    if expected_preview_sha256 is not None and expected_preview_sha256!=impact["preview_sha256"]:
        raise PermissionError("scheduler_preview_stale")
    if type(expected_revision) is not int or old["revision"]!=expected_revision:
        raise PermissionError("scheduler_config_revision_changed")
    if old["revision"] and old["definitions"]==desired:
        return old
    if old["revision"]>=MAX_REVISIONS:
        raise PermissionError("scheduler_config_history_limit")
    # Identity/job tombstones are retained; changing an owner's identity or
    # renaming a logical job must not reset its nomination history.
    ids=[r[0] for r in con.execute("SELECT schedule_id FROM cognitive_autonomy_schedules LIMIT 33")]
    if len(ids)>MAX_SCHEDULES or len(set(ids)|{r["schedule_id"] for r in desired})>MAX_SCHEDULES:
        raise PermissionError("scheduler_registry_capacity")
    revision=old["revision"]+1
    material={"schema":SCHEMA,"revision":revision,"previous_sha256":old["config_sha256"],
        "definitions":desired,"policy_sha256":digest(desired),"changed_at":stamp(current),
        "impact_preview_sha256":impact["preview_sha256"],
        "execution_allowed":False,"grants_authority":False}
    receipt=seal(material,"config_sha256")
    by_id={r["schedule_id"]:r for r in desired}
    changes=[]
    for sid in sorted(set(ids)|set(by_id)):
        prior=schedule_row(con,sid)
        if prior:
            previous,last=prior
            old_def=previous["definition"]
            definition=by_id.get(sid,{**old_def,"enabled":False})
            if (definition["owner"],job_key(definition))!=(old_def["owner"],job_key(old_def)):
                raise PermissionError("scheduler_owner_or_job_changed")
            if current<expiry(previous["changed_at"]) or (last and current<expiry(last["nominated_at"])):
                raise PermissionError("scheduler_clock_regressed")
            next_due=expiry(previous["next_due"]) if definition==old_def else max(expiry(previous["next_due"]),current+timedelta(seconds=definition["interval_seconds"]))
            count=previous["nomination_count"]; last_sha=previous["last_nomination_sha256"]
        else:
            definition=by_id[sid];last=None;count=0;last_sha=None
            if con.execute("SELECT 1 FROM cognitive_autonomy_schedules WHERE job_key=?",(job_key(definition),)).fetchone():
                raise PermissionError("scheduler_duplicate_job")
            next_due=current+timedelta(seconds=definition["interval_seconds"])
        r=seal({"schema":SCHEMA,"definition":definition,"config_revision":revision,
            "config_sha256":receipt["config_sha256"],"next_due":stamp(next_due),"changed_at":stamp(current),
            "nomination_count":count,"last_nomination_sha256":last_sha,"execution_allowed":False,
            "grants_authority":False},"schedule_sha256")
        changes.append((sid,definition,prior,r))
    con.execute("INSERT INTO cognitive_autonomy_schedule_config VALUES(?,?)",(revision,json.dumps(receipt,sort_keys=True)))
    for sid,definition,prior,r in changes:
        if prior:
            con.execute("UPDATE cognitive_autonomy_schedules SET config_revision=?,next_due=?,receipt_json=? WHERE schedule_id=?",
                (revision,r["next_due"],json.dumps(r,sort_keys=True),sid))
        else:
            con.execute("INSERT INTO cognitive_autonomy_schedules VALUES(?,?,?,?,?,NULL,?)",
                (sid,definition["owner"],job_key(definition),revision,r["next_due"],json.dumps(r,sort_keys=True)))
    return receipt

def nominate(con,schedule_id,expected_config_revision,expected_schedule_sha256,now,*,environ=None):
    """CAS consumes one due slot, never creates/claims a worker. No catch-up burst."""
    tx(con);current=clock(now);admission.require_open(con);cfg=config(con)
    desired=policy(environ)
    if cfg["revision"]!=expected_config_revision or cfg.get("policy_sha256")!=digest(desired):
        raise PermissionError("scheduler_config_stale")
    prior=schedule_row(con,schedule_id)
    if prior is None:
        raise PermissionError("scheduler_unknown_schedule")
    r,last=prior;definition=r["definition"]
    if (r["schedule_sha256"]!=expected_schedule_sha256 or r["config_revision"]!=cfg["revision"]
        or r["config_sha256"]!=cfg["config_sha256"] or definition not in desired or not definition["enabled"]):
        raise PermissionError("scheduler_schedule_stale_or_disabled")
    mode=mode_status(con,environ=environ,now=current)
    if definition["action"] not in ALLOW[mode["effective_mode"]]:
        raise PermissionError("scheduler_mode_denied")
    if current<expiry(r["changed_at"]) or current<expiry(r["next_due"]):
        raise PermissionError("scheduler_not_due_or_clock_regressed")
    if last and current<expiry(last["nominated_at"]):
        raise PermissionError("scheduler_clock_regressed")
    count=r["nomination_count"]+1
    if count>1000000:
        raise PermissionError("scheduler_nomination_limit")
    receipt=seal({"schema":SCHEMA,"schedule_id":schedule_id,"owner":definition["owner"],
        "job_key":job_key(definition),"sequence":count,"config_revision":cfg["revision"],
        "schedule_sha256":r["schedule_sha256"],"due_at":r["next_due"],"nominated_at":stamp(current),
        "mode_sha256":mode["mode_sha256"],"worker_claimed":False,"dispatch_performed":False,
        "execution_allowed":False,"grants_authority":False},"nomination_sha256")
    new=seal({**{k:v for k,v in r.items() if k!="schedule_sha256"},
        "next_due":stamp(current+timedelta(seconds=definition["interval_seconds"])),
        "nomination_count":count,"last_nomination_sha256":receipt["nomination_sha256"]},"schedule_sha256")
    if con.execute("UPDATE cognitive_autonomy_schedules SET next_due=?,last_nomination_json=?,receipt_json=? WHERE schedule_id=? AND receipt_json=?",
        (new["next_due"],json.dumps(receipt,sort_keys=True),json.dumps(new,sort_keys=True),schedule_id,json.dumps(r,sort_keys=True))).rowcount!=1:
        raise PermissionError("scheduler_nomination_conflict")
    return receipt
