"""PR37-132: atomic logical review reservation accounting.

Capacity is an operator-configured accounting envelope, not measured host
capacity. No native worker, physical allocation or dispatch is authorized.
All writes require a caller-owned SQLite IMMEDIATE transaction.
"""
import json
import os
from datetime import timezone
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_resources import DIMENSIONS,vector,verify_cycle_resources
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_decision_validity import verify_cycle_validity,current
from services.fabric.msc_plan_timing import instant

SCHEMA="MSC-RESOURCE-RESERVATION-1.0"
ENV="MSC_MASTER_REVIEW_RESOURCE_CAPACITY"
MAX_ACTIVE=128
MAX_SWEEP=50
DDL="""
CREATE TABLE IF NOT EXISTS cognitive_resource_reservations(
    cycle_id TEXT PRIMARY KEY REFERENCES cognitive_cycles(cycle_id),
    revision_sha256 TEXT NOT NULL, expires_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','released')),
    receipt_json TEXT NOT NULL, release_json TEXT, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_resource_reservation_expiry
    ON cognitive_resource_reservations(status,expires_at,cycle_id);
"""
RELEASE_REASONS=frozenset({"cancelled","expired","rejected","corrected","superseded","review_finished","review_revoked"})

def policy(environ=None):
    raw=(os.environ if environ is None else environ).get(ENV)
    if type(raw) is not str or len(raw)>2048:
        raise PermissionError("review_resource_capacity_unconfigured")
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:
                raise ValueError("duplicate_capacity_dimension")
            result[k]=v
        return result
    try:
        return vector(json.loads(raw,object_pairs_hook=unique))
    except (ValueError,TypeError,OverflowError,RecursionError):
        raise PermissionError("review_resource_capacity_invalid") from None

def stamp(now):
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("reservation_clock_missing")
    return now.astimezone(timezone.utc).isoformat(timespec="microseconds")

def seal(receipt,key):
    return {**receipt,key:digest(receipt)}

def verify(row):
    cid,revision,expires,status,raw,release_raw,created=row
    r=json.loads(raw)
    if (r.get("schema")!=SCHEMA or (r.get("cycle_id"),r.get("revision_sha256"),r.get("expires_at"))!=(cid,revision,expires)
        or r.get("reservation_sha256")!=digest({k:v for k,v in r.items() if k!="reservation_sha256"})
        or r.get("execution_allowed") is not False or r.get("physical_capacity_reserved") is not False
        or r.get("grants_authority") is not False
        or stamp(instant(expires))!=expires or stamp(instant(created))!=created
        or created>=expires):
        raise ValueError("reservation_receipt_mismatch")
    vector(r["demand"])
    if status=="released":
        release=json.loads(release_raw)
        if (release.get("schema")!=SCHEMA or release.get("reservation_sha256")!=r["reservation_sha256"] or release.get("cycle_id")!=cid
            or release.get("reason") not in RELEASE_REASONS or release.get("execution_allowed") is not False
            or release.get("grants_authority") is not False or release.get("physical_resource_released") is not False
            or stamp(instant(release.get("released_at")))!=release.get("released_at")
            or release["released_at"]<created
            or (release["reason"]=="expired" and release["released_at"]<expires)
            or release.get("release_sha256")!=digest({k:v for k,v in release.items() if k!="release_sha256"})):
            raise ValueError("reservation_release_mismatch")
    elif status!="active" or release_raw is not None:
        raise ValueError("reservation_state_mismatch")
    return r

SELECT="SELECT cycle_id,revision_sha256,expires_at,status,receipt_json,release_json,created_at FROM cognitive_resource_reservations"

def release(con,cycle_id,reason,now):
    if not con.in_transaction:
        raise RuntimeError("reservation_transaction_required")
    con.execute("SAVEPOINT resource_release")
    try:
        result=_release(con,cycle_id,reason,now)
    except BaseException:
        con.execute("ROLLBACK TO resource_release")
        con.execute("RELEASE resource_release")
        raise
    con.execute("RELEASE resource_release")
    return result

def _release(con,cycle_id,reason,now):
    if reason not in RELEASE_REASONS:
        raise ValueError("invalid_reservation_release_reason")
    row=con.execute(SELECT+" WHERE cycle_id=?",(cycle_id,)).fetchone()
    if row is None:
        return None
    r=verify(row)
    if row[3]=="released":
        if stamp(now)<json.loads(row[5])["released_at"]:
            raise ValueError("reservation_release_clock_regressed")
        return {**json.loads(row[5]),"duplicate":True}
    if stamp(now)<row[6]:
        raise ValueError("reservation_release_clock_regressed")
    if reason=="expired" and stamp(now)<r["expires_at"]:
        raise ValueError("reservation_not_expired")
    receipt=seal({"schema":SCHEMA,"cycle_id":cycle_id,"reservation_sha256":r["reservation_sha256"],
        "reason":reason,"released_at":stamp(now),"physical_resource_released":False,
        "execution_allowed":False,"grants_authority":False},"release_sha256")
    if con.execute("UPDATE cognitive_resource_reservations SET status='released',release_json=? WHERE cycle_id=? AND status='active' AND receipt_json=? AND created_at=? AND release_json IS NULL",
        (json.dumps(receipt,sort_keys=True),cycle_id,row[4],row[6])).rowcount!=1:
        raise ValueError("reservation_release_conflict")
    saved=con.execute(SELECT+" WHERE cycle_id=?",(cycle_id,)).fetchone()
    if saved is None or saved[:3]!=row[:3] or saved[6]!=row[6] or saved[3]!="released" or verify(saved)!=r or json.loads(saved[5])!=receipt:
        raise ValueError("reservation_release_postcondition")
    return {**receipt,"duplicate":False}

def sweep(con,now,limit=MAX_SWEEP):
    if not con.in_transaction:
        raise RuntimeError("reservation_transaction_required")
    if type(limit) is not int or not 1<=limit<=MAX_SWEEP:
        raise ValueError("invalid_reservation_sweep_limit")
    rows=con.execute("SELECT cycle_id FROM cognitive_resource_reservations WHERE status='active' AND expires_at<=? ORDER BY expires_at,cycle_id LIMIT ?",
        (stamp(now),limit)).fetchall()
    con.execute("SAVEPOINT resource_expiry_sweep")
    try:
        for (cid,) in rows:
            release(con,cid,"expired",now)
    except BaseException:
        con.execute("ROLLBACK TO resource_expiry_sweep")
        con.execute("RELEASE resource_expiry_sweep")
        raise
    con.execute("RELEASE resource_expiry_sweep")
    return len(rows)

def reconcile_revoked(con,now,limit=MAX_SWEEP):
    """Release only logical reservations bound to a durable exact revocation.
    Missing or corrupt evidence holds capacity rather than inventing cleanup.
    """
    if not con.in_transaction:
        raise RuntimeError("reservation_transaction_required")
    if type(limit) is not int or not 1<=limit<=MAX_SWEEP:
        raise ValueError("invalid_reservation_sweep_limit")
    active=con.execute(SELECT+" WHERE status='active' ORDER BY cycle_id LIMIT ?",(MAX_ACTIVE+1,)).fetchall()
    if len(active)>MAX_ACTIVE:
        raise ValueError("reservation_pool_count_exceeded")
    released=0
    con.execute("SAVEPOINT resource_revocation_reconcile")
    try:
        for row in active:
            r=verify(row)
            candidates=con.execute("""SELECT a.grant_id,a.receipt_json,v.receipt_json,v.cycle_id,v.revision_sha256,v.revoked_at,a.created_at
                FROM cognitive_plan_review_approvals a JOIN cognitive_plan_review_revocations v ON a.grant_id=v.grant_id
                WHERE a.cycle_id=? AND a.revision_sha256=? ORDER BY a.grant_id LIMIT 65""",
                (r["cycle_id"],r["revision_sha256"])).fetchall()
            if len(candidates)>64:
                raise ValueError("reservation_revocation_inventory_budget")
            for gid,raw,revoked,cid,revision,revoked_at,approved_at in candidates:
                approval=json.loads(raw)
                if approval.get("receipt_sha256")!=r["review_receipt_sha256"]:
                    continue
                v=json.loads(revoked)
                if (approval.get("receipt_sha256")!=digest({k:x for k,x in approval.items() if k!="receipt_sha256"})
                    or approval.get("schema")!="MSC-PLAN-REVIEW-1.0" or approval.get("operator_review_attested") is not True
                    or approval.get("execution_approval") is not False or approval.get("execution_allowed") is not False
                    or approval.get("grants_authority") is not False
                    or approval.get("grant_id")!=gid or approval.get("cycle_id")!=r["cycle_id"]
                    or approval.get("revision_sha256")!=r["revision_sha256"] or approval.get("scope_sha256")!=r["scope_sha256"]
                    or v.get("schema")!="MSC-PLAN-REVIEW-REVOCATION-1.0"
                    or v.get("revoke_sha256")!=digest({k:x for k,x in v.items() if k!="revoke_sha256"})
                    or (cid,revision)!=(r["cycle_id"],r["revision_sha256"])
                    or v.get("cycle_id")!=cid or v.get("revision_sha256")!=revision or v.get("grant_id")!=gid
                    or v.get("original_receipt_sha256")!=r["review_receipt_sha256"] or v.get("revoked_at")!=revoked_at
                    or v.get("review_grant_active") is not False or v.get("execution_allowed") is not False
                    or v.get("grants_authority") is not False or not instant(approved_at)<=instant(revoked_at)<=now):
                    raise ValueError("reservation_revocation_binding_invalid")
                release(con,r["cycle_id"],"review_revoked",now)
                released+=1
                break
            if released>=limit:
                break
    except BaseException:
        con.execute("ROLLBACK TO resource_revocation_reconcile")
        con.execute("RELEASE resource_revocation_reconcile")
        raise
    con.execute("RELEASE resource_revocation_reconcile")
    return released

def require_active_approval(con,reservation,now):
    from services.fabric.msc_plan_approval import store_or_check
    rows=con.execute("SELECT receipt_json,created_at FROM cognitive_plan_review_approvals WHERE cycle_id=? AND revision_sha256=? LIMIT 65",
        (reservation["cycle_id"],reservation["revision_sha256"])).fetchall()
    if len(rows)>64:
        raise ValueError("reservation_approval_inventory_budget")
    matches=[(json.loads(raw),created) for raw,created in rows if json.loads(raw).get("receipt_sha256")==reservation["review_receipt_sha256"]]
    if len(matches)!=1:
        raise PermissionError("reservation_active_approval_missing")
    approval,created=matches[0]
    if (approval.get("scope_sha256")!=reservation["scope_sha256"] or instant(created)>now
        or instant(approval["expires_at"])<instant(reservation["expires_at"])):
        raise PermissionError("reservation_active_approval_changed")
    store_or_check(con,approval,record=False,now=now)
    return True

def reserve(con,cycle,review,now,*,environ=None,require_host_headroom=False):
    if not con.in_transaction:
        raise RuntimeError("reservation_transaction_required")
    con.execute("SAVEPOINT resource_reserve")
    try:
        result=_reserve(con,cycle,review,now,environ=environ,require_host_headroom=require_host_headroom)
    except BaseException:
        con.execute("ROLLBACK TO resource_reserve")
        con.execute("RELEASE resource_reserve")
        raise
    con.execute("RELEASE resource_reserve")
    return result

def _reserve(con,cycle,review,now,*,environ=None,require_host_headroom=False):
    rev=verify_cycle_plan_revision(cycle)
    validity=verify_cycle_validity(cycle)
    if (not rev["declared"] or rev["scope_admitted"] is not True or not current(validity,now)["within_window"]
        or review["cycle_id"]!=cycle["cycle_id"] or review["revision_sha256"]!=rev["revision_sha256"]
        or review["operator_review_attested"] is not True or review["execution_approval"] is not False):
        raise PermissionError("reservation_review_binding_denied")
    resources=verify_cycle_resources(cycle)
    full=[r for r in resources["variants"] if r["kind"]=="all_declared_steps"]
    if not resources["declared"] or len(full)!=1 or full[0]["review_hold"]:
        raise PermissionError("reservation_demand_unverified")
    demand=vector(full[0]["total_reported_demand"])
    capacity=policy(environ)
    expires=min(instant(validity["expires_at"]),instant(review["expires_at"]))
    if expires<=now:
        raise PermissionError("reservation_review_expired")
    receipt=seal({"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],
        "scope_sha256":rev["scope_sha256"],"resource_receipt_sha256":resources["resource_sha256"],
        "review_receipt_sha256":review["receipt_sha256"],"demand":demand,
        "capacity_policy_sha256":digest(capacity),"expires_at":stamp(expires),
        "physical_capacity_reserved":False,"execution_allowed":False,"grants_authority":False},"reservation_sha256")
    sweep(con,now)
    if require_host_headroom:
        reconcile_revoked(con,now)
    existing=con.execute(SELECT+" WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()
    if existing:
        if stamp(now)<existing[6]:
            raise PermissionError("reservation_capacity_clock_regressed")
        if verify(existing)!=receipt:
            raise PermissionError("reservation_binding_changed")
        if existing[3]=="released" and stamp(now)<json.loads(existing[5])["released_at"]:
            raise PermissionError("reservation_capacity_clock_regressed")
        if existing[3]!="active" or not require_host_headroom:
            return {"receipt":receipt,"status":existing[3],"created":False,"execution_allowed":False}
    active=con.execute(SELECT+" WHERE status='active' ORDER BY cycle_id LIMIT ?",(MAX_ACTIVE+1,)).fetchall()
    if len(active)>MAX_ACTIVE or (existing is None and len(active)>=MAX_ACTIVE):
        raise PermissionError("reservation_pool_count_exceeded")
    used={k:0 for k in DIMENSIONS}
    concurrent=[]
    for row in active:
        prior=verify(row)
        if stamp(now)<row[6]:
            raise PermissionError("reservation_capacity_clock_regressed")
        if require_host_headroom:
            require_active_approval(con,prior,now)
        if prior["capacity_policy_sha256"]!=receipt["capacity_policy_sha256"]:
            raise PermissionError("reservation_capacity_policy_changed")
        if prior["cycle_id"]!=cycle["cycle_id"]:
            concurrent.append(prior["demand"])
            for k in DIMENSIONS:
                used[k]+=prior["demand"][k]
    if any(used[k]+demand[k]>capacity[k] for k in DIMENSIONS):
        raise PermissionError("reservation_pool_capacity_exceeded")
    if require_host_headroom:
        from services.fabric import msc_autonomy_resource_admission as host
        from services.fabric.msc_live_plan_feasibility import cumulative_headroom
        measured=host.inspect(con,now)
        if measured["blockers"] or cumulative_headroom(measured["sample"],measured["active_reservations"],[*concurrent,demand]):
            raise PermissionError("reservation_measured_host_headroom_denied")
    if existing is not None:
        return {"receipt":receipt,"status":existing[3],"created":False,"execution_allowed":False}
    con.execute("INSERT INTO cognitive_resource_reservations VALUES(?,?,?,'active',?,NULL,?)",
        (receipt["cycle_id"],receipt["revision_sha256"],receipt["expires_at"],json.dumps(receipt,sort_keys=True),stamp(now)))
    saved=con.execute(SELECT+" WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()
    post=con.execute(SELECT+" WHERE status='active' ORDER BY cycle_id LIMIT ?",(MAX_ACTIVE+1,)).fetchall()
    if [tuple(r) for r in post if r[0]!=cycle["cycle_id"]]!=[tuple(r) for r in active]:
        raise ValueError("reservation_admission_inventory_changed")
    if saved is None or saved[3]!="active" or verify(saved)!=receipt or saved[6]!=stamp(now) or policy(environ)!=capacity:
        raise ValueError("reservation_admission_postcondition")
    return {"receipt":receipt,"status":"active","created":True,"execution_allowed":False}
