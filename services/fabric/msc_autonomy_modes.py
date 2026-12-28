"""PR37-151: durable operator-configured autonomy mode; never an execution grant."""
import hashlib
import hmac
import json
import os
import sqlite3
from datetime import datetime,timezone
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_approval import unique,expiry,ID,HEX

SCHEMA="MSC-MASTER-AUTONOMY-MODE-1.0"
ENV="MSC_MASTER_AUTONOMY_MODE_GRANTS"
MODES=("OFF","OBSERVE","PROPOSE","SCOPED_EXECUTE")
MAX_TRANSITIONS=256
KEYS={"grant_id","operator","token_sha256","expected_revision","target_mode","expires_at"}
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_modes(
    revision INTEGER PRIMARY KEY CHECK(revision BETWEEN 1 AND 256),
    previous_sha256 TEXT NOT NULL,receipt_json TEXT NOT NULL);"""

def clock(now):
    if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("autonomy_clock_invalid")
    return now.astimezone(timezone.utc)

def policy(environ):
    raw=environ.get(ENV,"[]")
    if type(raw) is not str or len(raw)>65536:
        raise PermissionError("autonomy_mode_policy_invalid")
    try:
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>64:
            raise ValueError()
        ids=set();tokens=set()
        for r in rows:
            if type(r) is not dict or set(r)!=KEYS:
                raise ValueError()
            if any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("grant_id","operator")):
                raise ValueError()
            if type(r["token_sha256"]) is not str or not HEX.fullmatch(r["token_sha256"]):
                raise ValueError()
            if (type(r["expected_revision"]) is not int or not 0<=r["expected_revision"]<MAX_TRANSITIONS
                or r["target_mode"] not in MODES or r["grant_id"] in ids or r["token_sha256"] in tokens):
                raise ValueError()
            expiry(r["expires_at"])
            ids.add(r["grant_id"]);tokens.add(r["token_sha256"])
        return rows
    except (ValueError,TypeError,OverflowError,RecursionError):
        raise PermissionError("autonomy_mode_policy_invalid") from None

def genesis():
    return {"schema":SCHEMA,"revision":0,"mode":"OFF","mode_sha256":digest([SCHEMA,"genesis"])}

def stored(con):
    previous=genesis()
    rows=con.execute("SELECT revision,previous_sha256,receipt_json FROM cognitive_autonomy_modes ORDER BY revision LIMIT 257").fetchall()
    if len(rows)>MAX_TRANSITIONS:
        raise ValueError("autonomy_mode_history_budget")
    used=set()
    for seq,prior,raw in rows:
        if type(raw) is not str or len(raw)>16384:
            raise ValueError("autonomy_mode_receipt_limit")
        r=json.loads(raw,object_pairs_hook=unique)
        if (type(r) is not dict or set(r)!={"schema","revision","previous_mode","previous_sha256","mode","grant_fingerprint","expires_at","changed_at","execution_allowed","grants_authority","mode_sha256"} or r.get("schema")!=SCHEMA or seq!=previous["revision"]+1
            or type(r.get("revision")) is not int or r.get("revision")!=seq or prior!=previous["mode_sha256"] or r.get("previous_sha256")!=prior
            or r.get("previous_mode")!=previous["mode"] or r.get("mode") not in MODES
            or (seq==MAX_TRANSITIONS and r.get("mode")!="OFF")
            or r.get("mode_sha256")!=digest({k:v for k,v in r.items() if k!="mode_sha256"})
            or r.get("execution_allowed") is not False or r.get("grants_authority") is not False
            or type(r.get("grant_fingerprint")) is not str or not HEX.fullmatch(r["grant_fingerprint"])
            or r["grant_fingerprint"] in used or r["mode"]==previous["mode"]):
            raise ValueError("autonomy_mode_history_invalid")
        changed=expiry(r["changed_at"])
        if changed>=expiry(r["expires_at"]) or (previous["revision"] and changed<expiry(previous["changed_at"])):
            raise ValueError("autonomy_mode_history_clock_invalid")
        used.add(r["grant_fingerprint"])
        previous=r
    return previous

def status(con,*,environ=None,now=None):
    current=clock(datetime.now(timezone.utc) if now is None else now)
    result={"schema":SCHEMA,"configured_mode":"OFF","effective_mode":"OFF","revision":0,
        "status":"default_off","execution_allowed":False,"grants_authority":False,
        "autonomous_dispatch_available":False}
    try:
        r=stored(con)
        result.update(configured_mode=r["mode"],revision=r["revision"],mode_sha256=r["mode_sha256"])
        if not r["revision"] or r["mode"]=="OFF":
            if r["revision"]:
                result["status"]="configured_off"
            return result
        if r["revision"]>=MAX_TRANSITIONS:
            result["status"]="history_capacity_off"
            return result
        matches=[g for g in policy(os.environ if environ is None else environ)
                 if digest(g)==r["grant_fingerprint"] and g["target_mode"]==r["mode"]
                 and g["expected_revision"]==r["revision"]-1 and expiry(g["expires_at"])==expiry(r["expires_at"])
                 and expiry(g["expires_at"])>current]
        if len(matches)!=1 or expiry(r["expires_at"])<=current or expiry(r["changed_at"])>current:
            result["status"]="grant_expired_or_revoked"
            return result
        result.update(effective_mode=r["mode"],status="configured_review_boundary")
        return result
    except (ValueError,TypeError,KeyError,PermissionError,OverflowError,RecursionError,sqlite3.Error):
        return {**result,"effective_mode":"OFF","status":"invalid_mode_or_policy"}

def transition(con,headers,body,*,environ=None,now=None):
    if not con.in_transaction:
        raise RuntimeError("autonomy_mode_transaction_required")
    con.execute("SAVEPOINT autonomy_mode_transition")
    try:
        receipt=_transition(con,headers,body,environ=environ,now=now)
        if stored(con)!=receipt:
            raise ValueError("autonomy_mode_write_postcondition")
    except BaseException:
        con.execute("ROLLBACK TO autonomy_mode_transition")
        con.execute("RELEASE autonomy_mode_transition")
        raise
    con.execute("RELEASE autonomy_mode_transition")
    return receipt

def _transition(con,headers,body,*,environ=None,now=None):
    """Only a distinct exact operator grant may persist a new mode."""
    if not con.in_transaction:
        raise RuntimeError("autonomy_mode_transaction_required")
    current=clock(datetime.now(timezone.utc) if now is None else now)
    if (type(body) is not dict or set(body)!={"expected_revision","target_mode"}
        or type(body["expected_revision"]) is not int or body["target_mode"] not in MODES):
        raise ValueError("autonomy_mode_request_invalid")
    values=headers.get_all("Authorization",[]) if hasattr(headers,"get_all") else [
        v for k,v in headers.items() if type(k) is str and k.lower()=="authorization"]
    if len(values)!=1 or type(values[0]) is not str or not values[0].startswith("Bearer "):
        raise PermissionError("autonomy_mode_grant_required")
    token=values[0][7:]
    if not 32<=len(token)<=512 or any(not 33<=ord(c)<=126 for c in token):
        raise PermissionError("autonomy_mode_grant_required")
    hashed=hashlib.sha256(token.encode("ascii")).hexdigest()
    matches=[g for g in policy(os.environ if environ is None else environ)
             if hmac.compare_digest(g["token_sha256"],hashed) and expiry(g["expires_at"])>current
             and all(g[k]==body[k] for k in body)]
    if len(matches)!=1:
        raise PermissionError("autonomy_mode_grant_denied")
    grant=matches[0]
    old=stored(con)
    if old["revision"]!=body["expected_revision"] or old["revision"]>=MAX_TRANSITIONS:
        raise PermissionError("autonomy_mode_revision_changed")
    if old["revision"] and current<expiry(old["changed_at"]):
        raise PermissionError("autonomy_mode_clock_regressed")
    if old["revision"]==MAX_TRANSITIONS-1 and body["target_mode"]!="OFF":
        raise PermissionError("autonomy_mode_final_slot_reserved_for_off")
    if old["mode"]==body["target_mode"]:
        raise ValueError("autonomy_mode_no_change")
    r={"schema":SCHEMA,"revision":old["revision"]+1,"previous_mode":old["mode"],
       "previous_sha256":old["mode_sha256"],"mode":body["target_mode"],
       "grant_fingerprint":digest(grant),"expires_at":expiry(grant["expires_at"]).isoformat(),
       "changed_at":current.isoformat(),"execution_allowed":False,"grants_authority":False}
    r["mode_sha256"]=digest(r)
    con.execute("INSERT INTO cognitive_autonomy_modes VALUES(?,?,?)",
                (r["revision"],r["previous_sha256"],json.dumps(r,sort_keys=True)))
    if grant not in policy(os.environ if environ is None else environ):
        raise PermissionError("autonomy_mode_grant_changed_during_transition")
    return r
