"""PR37-167: separately authorized, exact-scope replay review receipts.

This does not reopen a task, reset its budget, renew its original authority,
or dispatch work. A review receipt records an operator's request only.
"""
from services.fabric.msc_autonomy_atomic import atomic
import hashlib
import hmac
import json
import os
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_dead_letters as dead
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock,status
from services.fabric.msc_autonomy_allowlist import ALLOW
from services.fabric.msc_plan_approval import expiry,unique,ID,HEX
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-SCOPED-REPLAY-1.0"
ENV="MSC_MASTER_AUTONOMY_REPLAY_REVIEW_GRANTS"
FIELDS={"grant_id","operator","token_sha256","task_id","preview_sha256","idempotency_key","expires_at"}

def preview(con,tid,now,*,environ=None):
    scheduler.tx(con);current=clock(now);task=tasks.load(con,tid)
    entry=dead.inspect_task(con,tid,current)
    if entry is None:
        raise PermissionError("autonomy_replay_not_dead_letter")
    from services.fabric import msc_autonomy_pause as admission
    control=admission.load(con)
    if control["revision"] and current<expiry(control["changed_at"]):
        raise PermissionError("autonomy_replay_clock_regressed")
    cfg=scheduler.config(con);mode=status(con,environ=environ,now=current)
    desired=scheduler.policy(environ)
    definition={"schedule_id":task["schedule_id"],"owner":task["owner"],"project":task["project"],"action":task["action"]}
    matching=[d for d in desired if all(d[k]==v for k,v in definition.items()) and d["enabled"]]
    if len(matching)!=1 or cfg.get("policy_sha256")!=digest(desired) or task["action"] not in ALLOW[mode["effective_mode"]]:
        raise PermissionError("autonomy_replay_current_review_scope_denied")
    schedule=scheduler.schedule_row(con,task["schedule_id"])
    if schedule is None or schedule[0]["definition"]!=matching[0] or schedule[0]["config_sha256"]!=cfg["config_sha256"]:
        raise PermissionError("autonomy_replay_native_schedule_changed")
    if admission.load(con)!=control or scheduler.config(con)!=cfg or status(con,environ=environ,now=current)!=mode:
        raise PermissionError("autonomy_replay_context_changed")
    material={"schema":SCHEMA,"task_id":tid,"task_revision":task["revision"],"task_sha256":task["task_sha256"],
        "scope":definition,"original_mode_sha256":task["mode_sha256"],"original_config_sha256":task["config_sha256"],
        "original_expires_at":task["expires_at"],"current_mode_sha256":mode["mode_sha256"],"current_config_sha256":cfg["config_sha256"],
        "admission_control_sha256":control["control_sha256"],"admission_control_revision":control["revision"],
        "dead_letter_sha256":entry["entry_sha256"],"failure_codes":entry["failure_codes"],
        "recovery_prerequisites":entry["recovery_prerequisites"],"review_only":True,"execution_allowed":False,
        "grants_authority":False,"reopen_allowed":False,"budget_reset_allowed":False}
    return {**material,"preview_sha256":digest(material)}

def policy(environ):
    try:
        raw=environ.get(ENV,"[]")
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>64:
            raise ValueError()
        ids=set();tokens=set();keys=set()
        for r in rows:
            if type(r) is not dict or set(r)!=FIELDS:
                raise ValueError()
            if any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("grant_id","operator","idempotency_key")):
                raise ValueError()
            if any(type(r[k]) is not str or not HEX.fullmatch(r[k]) for k in ("task_id","preview_sha256","token_sha256")):
                raise ValueError()
            if r["grant_id"] in ids or r["token_sha256"] in tokens or r["idempotency_key"] in keys:
                raise ValueError()
            expiry(r["expires_at"]);ids.add(r["grant_id"]);tokens.add(r["token_sha256"]);keys.add(r["idempotency_key"])
        return rows
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise PermissionError("autonomy_replay_policy_invalid") from None

def authorize(tid,pin,key,token,now,environ):
    if any(type(v) is not str or not HEX.fullmatch(v) for v in (tid,pin)) or type(key) is not str or not ID.fullmatch(key):
        raise ValueError("autonomy_replay_request_invalid")
    if type(token) is not str or not 32<=len(token)<=512 or any(not 33<=ord(c)<=126 for c in token):
        raise PermissionError("autonomy_replay_grant_required")
    hashed=hashlib.sha256(token.encode("ascii")).hexdigest()
    matches=[g for g in policy(os.environ if environ is None else environ)
             if hmac.compare_digest(g["token_sha256"],hashed) and expiry(g["expires_at"])>now
             and (g["task_id"],g["preview_sha256"],g["idempotency_key"])==(tid,pin,key)]
    if len(matches)!=1:
        raise PermissionError("autonomy_replay_grant_denied")
    return matches[0]

@atomic
def request(con,tid,pin,key,token,now,*,environ=None):
    scheduler.tx(con);current=clock(now)
    from services.fabric import msc_autonomy_pause as admission
    admission.require_open(con)
    control=admission.load(con)
    grant=authorize(tid,pin,key,token,current,environ)
    p=preview(con,tid,current,environ=environ)
    if p["preview_sha256"]!=pin:
        raise PermissionError("autonomy_replay_preview_changed")
    row=con.execute("SELECT grant_id,task_id,receipt_json FROM cognitive_autonomy_replay_reviews WHERE idempotency_key=?",(key,)).fetchone()
    if row:
        gid,sid,raw=row
        if len(raw)>65536:
            raise ValueError("autonomy_replay_receipt_limit")
        r=json.loads(raw,object_pairs_hook=unique)
        if (type(r) is not dict or r.get("schema")!=SCHEMA or r.get("status")!="REVIEW_RECORDED"
            or set(r)!={"schema","idempotency_key","grant_id","grant_fingerprint","operator","preview","recorded_at","status","execution_allowed","grants_authority","reopen_allowed","budget_reset_allowed","receipt_sha256"}
            or (r.get("grant_id"),r.get("operator"))!=(grant["grant_id"],grant["operator"])
            or r.get("receipt_sha256")!=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
            or (gid,sid,r.get("grant_fingerprint"),r.get("idempotency_key"),r.get("preview"))!=(grant["grant_id"],tid,digest(grant),key,p)
            or r.get("execution_allowed") is not False or r.get("grants_authority") is not False
            or r.get("reopen_allowed") is not False or r.get("budget_reset_allowed") is not False):
            raise PermissionError("autonomy_replay_receipt_conflict")
        if not expiry(tasks.load(con,tid)["changed_at"])<=expiry(r["recorded_at"])<expiry(grant["expires_at"]):
            raise PermissionError("autonomy_replay_receipt_clock_invalid")
        if current<expiry(r["recorded_at"]):
            raise PermissionError("autonomy_replay_clock_regressed")
        admission.require_open(con)
        if admission.load(con)!=control or authorize(tid,pin,key,token,current,environ)!=grant or preview(con,tid,current,environ=environ)!=p:
            raise PermissionError("autonomy_replay_policy_or_preview_changed")
        return r
    if con.execute("SELECT 1 FROM cognitive_autonomy_replay_reviews WHERE grant_id=?",(grant["grant_id"],)).fetchone():
        raise PermissionError("autonomy_replay_grant_consumed")
    if con.execute("SELECT COUNT(*) FROM cognitive_autonomy_replay_reviews").fetchone()[0]>=1024:
        raise PermissionError("autonomy_replay_registry_capacity")
    material={"schema":SCHEMA,"idempotency_key":key,"grant_id":grant["grant_id"],"grant_fingerprint":digest(grant),
        "operator":grant["operator"],"preview":p,"recorded_at":scheduler.stamp(current),
        "status":"REVIEW_RECORDED","execution_allowed":False,"grants_authority":False,
        "reopen_allowed":False,"budget_reset_allowed":False}
    r={**material,"receipt_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_replay_reviews VALUES(?,?,?,?)",(key,grant["grant_id"],tid,json.dumps(r,sort_keys=True)))
    saved=con.execute("SELECT grant_id,task_id,receipt_json FROM cognitive_autonomy_replay_reviews WHERE idempotency_key=?",(key,)).fetchone()
    if saved is None or tuple(saved[:2])!=(grant["grant_id"],tid) or json.loads(saved[2])!=r:
        raise ValueError("autonomy_replay_persistence_invalid")
    admission.require_open(con)
    if admission.load(con)!=control or authorize(tid,pin,key,token,current,environ)!=grant or preview(con,tid,current,environ=environ)!=p:
        raise PermissionError("autonomy_replay_policy_or_preview_changed")
    return r
