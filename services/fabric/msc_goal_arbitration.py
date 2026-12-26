"""PR37-116: bounded goal contention index and non-authorizing arbitration proposals."""
import re
import hashlib
import hmac
import json
import os
from datetime import datetime,timezone
from services.fabric.msc_plan_approval import expiry,unique,HEX
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_multi_goal_context import inspect

SCHEMA="MSC-GOAL-ARBITRATION-1.0"
FIELD="goal_resource_claims"
ID=re.compile(r"[a-z][a-z0-9_.-]{0,79}\Z")
MAX_UNITS=10**15

def parse(observations,context):
    if FIELD not in observations:
        return []
    raw=observations[FIELD]
    if not context["multiple_goals"] or type(raw) is not dict or set(raw)!={"schema","resources"} or raw["schema"]!=SCHEMA:
        raise ValueError("invalid_goal_resource_claims")
    resources=raw["resources"]
    if type(resources) is not list or not 1<=len(resources)<=16:
        raise ValueError("invalid_goal_resource_count")
    goals={r["goal_id"] for r in context["contexts"]}
    seen=set()
    normalized=[]
    for resource in resources:
        if type(resource) is not dict or set(resource)!={"resource_id","capacity","claims"}:
            raise ValueError("invalid_goal_resource")
        key,cap,claims=resource["resource_id"],resource["capacity"],resource["claims"]
        if (type(key) is not str or not ID.fullmatch(key) or key in seen
                or type(cap) is not int or not 1<=cap<=MAX_UNITS
                or type(claims) is not list or not 1<=len(claims)<=8):
            raise ValueError("invalid_goal_resource")
        seen.add(key)
        owners=set()
        for claim in claims:
            if type(claim) is not dict or set(claim)!={"goal_id","mode","units"}:
                raise ValueError("invalid_goal_resource_claim")
            gid,mode,units=claim["goal_id"],claim["mode"],claim["units"]
            if (type(gid) is not str or gid not in goals or gid in owners
                    or mode not in ("shared","exclusive") or type(units) is not int or not 1<=units<=MAX_UNITS):
                raise ValueError("invalid_goal_resource_claim")
            owners.add(gid)
        normalized.append({"resource_sha256":digest(key),"reported_capacity":cap,
                           "claims":sorted(claims,key=lambda x:x["goal_id"])})
    return sorted(normalized,key=lambda x:x["resource_sha256"])

def assess(goal,observations,constraints,scoped):
    context=inspect(goal,observations,constraints)
    resources=parse(observations,context)
    goals=sorted(r["goal_id"] for r in context["contexts"])
    conflicts=[]
    def add(kind,ref,participants,details):
        material={"kind":kind,"reference_sha256":ref,"participants":sorted(participants),"details":details}
        conflicts.append({"conflict_id":digest(material),**material,"winner":None,"status":"owner_review_required"})
    targets={}
    for row in context["contexts"]:
        for target,value in row["target_projection"].items():
            targets.setdefault(target,[]).append((row["goal_id"],value))
    for target,claims in sorted(targets.items()):
        if len(claims)>1:
            kind="incompatible_target" if len({v for _,v in claims})>1 else "shared_target_requires_review"
            add(kind,digest(target),[k for k,_ in claims],{"target_value_digests":sorted({v for _,v in claims})})
    for resource in resources:
        claims=resource["claims"]
        owners=[r["goal_id"] for r in claims]
        total=sum(r["units"] for r in claims)
        if total>resource["reported_capacity"]:
            add("reported_capacity_exceeded",resource["resource_sha256"],owners,
                {"reported_capacity":resource["reported_capacity"],"reported_total":total})
        if len(claims)>1 and any(r["mode"]=="exclusive" for r in claims):
            add("exclusive_resource_contention",resource["resource_sha256"],owners,
                {"exclusive_claim_count":sum(r["mode"]=="exclusive" for r in claims)})
    covered={r["goal_id"] for resource in resources for r in resource["claims"]}
    result={"schema":SCHEMA,"multiple_goals":context["multiple_goals"],
        "context_sha256":digest(context),"scope_admitted":scoped is True,
        "goal_ids":goals,"resources":resources,"conflicts":sorted(conflicts,key=lambda x:x["conflict_id"]),
        "goals_without_resource_claims":sorted(set(goals)-covered),
        "review_hold":bool(context["multiple_goals"]),"native_resources_verified":False,
        "resource_lock_acquired":False,"cross_cycle_conflict_scan_performed":False,
        "automatic_winner":None,"execution_allowed":False,"grants_authority":False}
    return {**result,"arbitration_sha256":digest(result)}

def propose(receipt,request):
    """Validate an exact candidate choice; never settle a conflict or acquire a lock."""
    if type(request) is not dict or set(request)!={"arbitration_sha256","conflict_id","preferred_goal_id"}:
        raise ValueError("invalid_goal_arbitration_proposal")
    material={k:v for k,v in receipt.items() if k!="arbitration_sha256"}
    if (receipt.get("schema")!=SCHEMA or receipt.get("arbitration_sha256")!=digest(material)
        or request["arbitration_sha256"]!=receipt["arbitration_sha256"]
        or receipt["scope_admitted"] is not True):
        raise ValueError("goal_arbitration_snapshot_mismatch")
    rows=[r for r in receipt["conflicts"] if r["conflict_id"]==request["conflict_id"]]
    if len(rows)!=1 or request["preferred_goal_id"] not in rows[0]["participants"]:
        raise ValueError("goal_arbitration_choice_denied")
    return {"schema":SCHEMA,**request,"status":"proposal_only","owner_authenticated":False,
            "conflict_resolved":False,"resource_lock_acquired":False,"execution_allowed":False,"grants_authority":False}

def verify_cycle_arbitration(cycle):
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
                    cycle["context_manifest"]["scope_admission_checked"])
    if canonical(expected)!=canonical(cycle["evidence"]["goal_arbitration"]):
        raise ValueError("goal_arbitration_receipt_mismatch")
    if expected["review_hold"] and cycle["evidence"]["missing_information"]["prerequisites_unresolved"] is not True:
        raise ValueError("goal_arbitration_hold_missing")
    return expected

OWNER_ENV="MSC_MASTER_GOAL_ARBITRATION_GRANTS"
OWNER_SCHEMA="MSC-GOAL-ARBITRATION-OWNER-1.0"
RESOURCE_CONFLICTS=frozenset({"reported_capacity_exceeded","exclusive_resource_contention"})
DDL="""CREATE TABLE IF NOT EXISTS cognitive_goal_arbitration_decisions(
 cycle_id TEXT NOT NULL REFERENCES cognitive_cycles(cycle_id),
 conflict_id TEXT NOT NULL,
 resource_key TEXT,
 receipt_json TEXT NOT NULL,
 PRIMARY KEY(cycle_id,conflict_id));
CREATE TABLE IF NOT EXISTS cognitive_goal_resource_locks(
 resource_key TEXT PRIMARY KEY,cycle_id TEXT NOT NULL,
 preferred_goal_id TEXT NOT NULL,expires_at TEXT NOT NULL,receipt_sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_goal_resource_lock_expirations(
 resource_key TEXT NOT NULL,previous_choice_sha256 TEXT NOT NULL,
 previous_cycle_id TEXT NOT NULL,expired_at TEXT NOT NULL,
 PRIMARY KEY(resource_key,previous_choice_sha256));
"""
MAX_GRANTS=64
MAX_LOCKS=64

def owner_policy(environ=None):
    raw=(os.environ if environ is None else environ).get(OWNER_ENV,"[]")
    try:
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>MAX_GRANTS:
            raise ValueError()
        seen=set();tokens=set()
        for grant in rows:
            if (type(grant) is not dict or set(grant)!={"grant_id","operator","cycle_id","arbitration_sha256",
                   "conflict_id","preferred_goal_id","token_sha256","expires_at"}
                or any(type(grant[k]) is not str or len(grant[k])>160 or not grant[k]
                    for k in ("grant_id","operator","cycle_id","preferred_goal_id"))
                or type(grant["preferred_goal_id"]) is not str or not ID.fullmatch(grant["preferred_goal_id"])
                or any(type(grant[k]) is not str or not HEX.fullmatch(grant[k])
                    for k in ("arbitration_sha256","conflict_id","token_sha256"))
                or grant["grant_id"] in seen or grant["token_sha256"] in tokens):
                raise ValueError()
            expiry(grant["expires_at"])
            seen.add(grant["grant_id"]);tokens.add(grant["token_sha256"])
        return rows
    except (TypeError,ValueError,OverflowError,RecursionError,KeyError):
        raise PermissionError("goal_arbitration_owner_policy_invalid") from None

def owner_authorize(headers,body,*,environ=None,now=None):
    if type(body) is not dict or set(body)!={"cycle_id","arbitration_sha256","conflict_id","preferred_goal_id"}:
        raise ValueError("invalid_goal_arbitration_owner_request")
    if (type(body["cycle_id"]) is not str or not body["cycle_id"]
        or type(body["preferred_goal_id"]) is not str or not ID.fullmatch(body["preferred_goal_id"])
        or any(type(body[k]) is not str or not HEX.fullmatch(body[k]) for k in ("arbitration_sha256","conflict_id"))):
        raise ValueError("invalid_goal_arbitration_owner_request")
    values=headers.get_all("Authorization",[]) if hasattr(headers,"get_all") else [
        v for k,v in headers.items() if type(k) is str and k.lower()=="authorization"]
    if len(values)!=1 or type(values[0]) is not str or not values[0].startswith("Bearer "):
        raise PermissionError("goal_arbitration_owner_grant_required")
    token=values[0][7:]
    if not 32<=len(token)<=512 or any(not 33<=ord(c)<=126 for c in token):
        raise PermissionError("goal_arbitration_owner_grant_required")
    pin=hashlib.sha256(token.encode("ascii")).hexdigest()
    now=datetime.now(timezone.utc) if now is None else now
    if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise PermissionError("goal_arbitration_clock_unverified")
    matches=[x for x in owner_policy(environ) if all(x[k]==body[k] for k in body)
        and hmac.compare_digest(x["token_sha256"],pin) and expiry(x["expires_at"])>now]
    if len(matches)!=1:
        raise PermissionError("goal_arbitration_owner_grant_denied")
    return matches[0]

def lock_origin(con,resource_key,lock):
    rows=con.execute("SELECT receipt_json FROM cognitive_goal_arbitration_decisions WHERE cycle_id=? AND resource_key=? LIMIT 33",
        (lock[0],resource_key)).fetchall()
    if len(rows)>32:
        raise ValueError("goal_arbitration_lock_origin_budget")
    origins=[json.loads(row[0]) for row in rows]
    matches=[r for r in origins if r.get("choice_sha256")==lock[3]]
    if len(matches)!=1:
        raise ValueError("goal_arbitration_lock_origin_missing")
    origin=matches[0]
    if (origin.get("resource_key")!=resource_key or origin.get("cycle_id")!=lock[0]
        or origin.get("preferred_goal_id")!=lock[1] or origin.get("expires_at")!=lock[2]
        or origin.get("grants_authority") is not False or origin.get("external_execution_allowed") is not False
        or origin.get("choice_sha256")!=digest({k:v for k,v in origin.items() if k!="choice_sha256"})):
        raise ValueError("goal_arbitration_lock_origin_changed")
    return origin

def record_owner_choice(con,cycle_id,arbitration,body,grant,now):
    if not con.in_transaction:
        raise ValueError("goal_arbitration_transaction_required")
    con.execute("SAVEPOINT goal_arbitration_choice")
    try:
        result=_record_owner_choice(con,cycle_id,arbitration,body,grant,now)
    except BaseException:
        con.execute("ROLLBACK TO goal_arbitration_choice")
        con.execute("RELEASE goal_arbitration_choice")
        raise
    con.execute("RELEASE goal_arbitration_choice")
    return result

def _record_owner_choice(con,cycle_id,arbitration,body,grant,now):
    """Same-Core-DB concurrency fence. A declared resource is not a real host lock."""
    if not con.in_transaction:
        raise ValueError("goal_arbitration_transaction_required")
    if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise PermissionError("goal_arbitration_clock_unverified")
    if (type(cycle_id) is not str or body.get("cycle_id")!=cycle_id
        or arbitration.get("scope_admitted") is not True
        or arbitration.get("arbitration_sha256")!=body.get("arbitration_sha256")
        or arbitration.get("arbitration_sha256")!=digest({k:v for k,v in arbitration.items() if k!="arbitration_sha256"})
        or any(grant.get(k)!=body.get(k) for k in body)
        or expiry(grant["expires_at"])<=now):
        raise PermissionError("goal_arbitration_owner_binding_denied")
    proposal=propose(arbitration,{k:body[k] for k in ("arbitration_sha256","conflict_id","preferred_goal_id")})
    conflict=next(x for x in arbitration["conflicts"] if x["conflict_id"]==body["conflict_id"])
    resource_key=conflict["reference_sha256"] if conflict["kind"] in RESOURCE_CONFLICTS else None
    material={"schema":OWNER_SCHEMA,"cycle_id":cycle_id,"arbitration_sha256":arbitration["arbitration_sha256"],
        "conflict_id":conflict["conflict_id"],"preferred_goal_id":body["preferred_goal_id"],
        "grant_id":grant["grant_id"],"operator":grant["operator"],"grant_sha256":digest(grant),
        "resource_key":resource_key,"expires_at":expiry(grant["expires_at"]).isoformat(),
        "owner_grant_authenticated":True,"owner_identity_independently_verified":False,
        "conflict_decision_recorded":True,"conflict_resolved_in_live_world":False,
        "reported_resource_lock_recorded":resource_key is not None,
        "native_capacity_verified":False,"distributed_lock_acquired":False,
        "external_execution_allowed":False,"grants_authority":False}
    receipt={**material,"choice_sha256":digest(material)}
    existing=con.execute("SELECT receipt_json FROM cognitive_goal_arbitration_decisions WHERE cycle_id=? AND conflict_id=?",
        (cycle_id,conflict["conflict_id"])).fetchone()
    if existing:
        if json.loads(existing[0])!=receipt:
            raise PermissionError("goal_arbitration_already_decided")
        if resource_key is not None:
            lock=con.execute("SELECT cycle_id,preferred_goal_id,expires_at,receipt_sha256 FROM cognitive_goal_resource_locks WHERE resource_key=?",(resource_key,)).fetchone()
            if lock is None or lock[0]!=cycle_id or lock[1]!=body["preferred_goal_id"] or expiry(lock[2])<=now:
                raise PermissionError("goal_arbitration_current_lock_missing")
            lock_origin(con,resource_key,lock)
            if expiry(lock[2])<expiry(receipt["expires_at"]):
                raise PermissionError("goal_arbitration_choice_outlasts_resource_lock")
        return receipt
    if resource_key is not None:
        lock=con.execute("SELECT cycle_id,preferred_goal_id,expires_at,receipt_sha256 FROM cognitive_goal_resource_locks WHERE resource_key=?",
            (resource_key,)).fetchone()
        if lock is not None and expiry(lock[2])<=now:
            # Retire only the confirmed expired advisory lock, with a durable
            # tombstone. No active lock is ever preempted.
            lock_origin(con,resource_key,lock)
            con.execute("INSERT INTO cognitive_goal_resource_lock_expirations VALUES(?,?,?,?)",
                (resource_key,lock[3],lock[0],now.astimezone(timezone.utc).isoformat()))
            expiration=con.execute("SELECT * FROM cognitive_goal_resource_lock_expirations WHERE resource_key=? AND previous_choice_sha256=?",(resource_key,lock[3])).fetchone()
            if expiration is None or tuple(expiration)!=(resource_key,lock[3],lock[0],now.astimezone(timezone.utc).isoformat()):
                raise ValueError("goal_arbitration_lock_expiration_postcondition")
            if con.execute("DELETE FROM cognitive_goal_resource_locks WHERE resource_key=? AND receipt_sha256=?",
                (resource_key,lock[3])).rowcount!=1:
                raise ValueError("goal_arbitration_expired_lock_changed")
            lock=None
        if lock is not None:
            lock_origin(con,resource_key,lock)
            if lock[0]!=cycle_id or lock[1]!=body["preferred_goal_id"]:
                raise PermissionError("goal_arbitration_resource_busy")
            if expiry(material["expires_at"])>expiry(lock[2]):
                raise PermissionError("goal_arbitration_choice_outlasts_resource_lock")
        elif con.execute("SELECT COUNT(*) FROM cognitive_goal_resource_locks").fetchone()[0]>=MAX_LOCKS:
            raise PermissionError("goal_arbitration_lock_budget")
        if lock is None:
            # A lost active lock is not a released resource. Fail closed if
            # any retained choice still claims an unexpired review reservation.
            prior=con.execute("SELECT receipt_json FROM cognitive_goal_arbitration_decisions WHERE resource_key=? LIMIT 65",(resource_key,)).fetchall()
            if len(prior)>64:
                raise PermissionError("goal_arbitration_resource_history_budget")
            for (raw,) in prior:
                previous=json.loads(raw,object_pairs_hook=unique)
                if (previous.get("resource_key")!=resource_key or previous.get("choice_sha256")!=digest({k:v for k,v in previous.items() if k!="choice_sha256"})):
                    raise ValueError("goal_arbitration_resource_history_changed")
                if expiry(previous["expires_at"])>now:
                    raise PermissionError("goal_arbitration_unexpired_lock_missing")
            con.execute("INSERT INTO cognitive_goal_resource_locks VALUES(?,?,?,?,?)",
                (resource_key,cycle_id,body["preferred_goal_id"],material["expires_at"],receipt["choice_sha256"]))
    prior_retirements=con.execute("SELECT * FROM cognitive_goal_resource_lock_expirations WHERE resource_key=? ORDER BY previous_choice_sha256 LIMIT 65",(resource_key,)).fetchall()
    if len(prior_retirements)>64:
        raise PermissionError("goal_arbitration_retirement_history_budget")
    con.execute("INSERT INTO cognitive_goal_arbitration_decisions VALUES(?,?,?,?)",
        (cycle_id,conflict["conflict_id"],resource_key,json.dumps(receipt,sort_keys=True)))
    saved=con.execute("SELECT receipt_json FROM cognitive_goal_arbitration_decisions WHERE cycle_id=? AND conflict_id=?",(cycle_id,conflict["conflict_id"])).fetchone()
    if saved is None or json.loads(saved[0])!=receipt or con.execute("SELECT * FROM cognitive_goal_resource_lock_expirations WHERE resource_key=? ORDER BY previous_choice_sha256 LIMIT 65",(resource_key,)).fetchall()!=prior_retirements:
        raise ValueError("goal_arbitration_choice_postcondition")
    if resource_key is not None:
        lock=con.execute("SELECT cycle_id,preferred_goal_id,expires_at,receipt_sha256 FROM cognitive_goal_resource_locks WHERE resource_key=?",(resource_key,)).fetchone()
        if lock is None or lock[0]!=cycle_id or lock[1]!=body["preferred_goal_id"] or expiry(lock[2])<=now:
            raise ValueError("goal_arbitration_lock_postcondition")
        if expiry(lock[2])<expiry(receipt["expires_at"]):
            raise ValueError("goal_arbitration_lock_duration_postcondition")
        lock_origin(con,resource_key,lock)
    return receipt
