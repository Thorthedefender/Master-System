"""PR37-108: exact, revocable operator review binding. Never execution authority."""
import hashlib
import hmac
import json
import os
import re
from datetime import datetime, timezone
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import IMPACT_SCHEMA, require_pinned_revision
from services.system.msc_master_runtime_context import PROJECT

ENV = "MSC_MASTER_PLAN_REVIEW_GRANTS"
SCHEMA = "MSC-PLAN-REVIEW-1.0"
ACTION = "review_candidate_plan"
HEX = re.compile(r"[0-9a-f]{64}\Z")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}\Z")
BIND = ("cycle_id","project","scope_sha256","revision_sha256","action")
KEYS = set(BIND) | {"grant_id","reviewer","token_sha256","expires_at"}
DDL = """CREATE TABLE IF NOT EXISTS cognitive_plan_review_approvals (
    grant_id TEXT PRIMARY KEY, cycle_id TEXT NOT NULL, revision_sha256 TEXT NOT NULL,
    receipt_json TEXT NOT NULL, created_at TEXT NOT NULL)"""
REVOCATIONS_DDL="""CREATE TABLE IF NOT EXISTS cognitive_plan_review_revocations (
    grant_id TEXT PRIMARY KEY REFERENCES cognitive_plan_review_approvals(grant_id),
    cycle_id TEXT NOT NULL, revision_sha256 TEXT NOT NULL,
    receipt_json TEXT NOT NULL, revoked_at TEXT NOT NULL)"""

def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("duplicate_plan_grant_field")
        result[key]=value
    return result

def expiry(value):
    if type(value) is not str or len(value)>40:
        raise ValueError("invalid_plan_grant_expiry")
    parsed=datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("invalid_plan_grant_expiry")
    return parsed.astimezone(timezone.utc)

def policy(environ):
    raw=environ.get(ENV,"[]")
    try:
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>64:
            raise ValueError()
        ids,tokens=set(),set()
        for row in rows:
            if type(row) is not dict or set(row)!=KEYS:
                raise ValueError()
            if any(type(row[k]) is not str or not ID.fullmatch(row[k]) for k in ("grant_id","reviewer","cycle_id")):
                raise ValueError()
            if any(type(row[k]) is not str or not HEX.fullmatch(row[k]) for k in ("scope_sha256","revision_sha256","token_sha256")):
                raise ValueError()
            if row["project"]!=PROJECT or row["action"]!=ACTION or row["grant_id"] in ids or row["token_sha256"] in tokens:
                raise ValueError()
            expiry(row["expires_at"])
            ids.add(row["grant_id"])
            tokens.add(row["token_sha256"])
        return rows
    except (ValueError,TypeError,OverflowError,RecursionError):
        raise PermissionError("plan_review_policy_invalid") from None

def authorize(headers,body,*,environ=None,now=None):
    if type(body) is not dict or set(body)!=set(BIND):
        raise ValueError("invalid_plan_review_request")
    if (type(body["cycle_id"]) is not str or not ID.fullmatch(body["cycle_id"])
        or any(type(body[k]) is not str or not HEX.fullmatch(body[k]) for k in ("scope_sha256","revision_sha256"))
        or body["project"]!=PROJECT or body["action"]!=ACTION):
        raise PermissionError("plan_review_scope_denied")
    if hasattr(headers,"get_all"):
        values=headers.get_all("Authorization",[])
    else:
        values=[value for name,value in headers.items() if type(name) is str and name.lower()=="authorization"]
    if len(values)!=1 or type(values[0]) is not str or not values[0].startswith("Bearer "):
        raise PermissionError("plan_review_grant_required")
    token=values[0][7:]
    if not 32<=len(token)<=512 or any(not 33<=ord(c)<=126 for c in token):
        raise PermissionError("plan_review_grant_required")
    hashed=hashlib.sha256(token.encode("ascii")).hexdigest()
    matches=[row for row in policy(os.environ if environ is None else environ)
             if hmac.compare_digest(hashed,row["token_sha256"])]
    current=datetime.now(timezone.utc) if now is None else now
    if not isinstance(current,datetime) or current.tzinfo is None or current.utcoffset() is None:
        raise PermissionError("plan_review_clock_unverified")
    if (len(matches)!=1 or expiry(matches[0]["expires_at"])<=current
        or any(matches[0][key]!=body[key] for key in BIND)):
        raise PermissionError("plan_review_grant_denied")
    return matches[0]

def review_receipt(cycle, grant):
    revision=cycle["evidence"]["plan_revision"]
    if (revision["schema"]!=IMPACT_SCHEMA or not revision["declared"] or revision["scope_admitted"] is not True
        or cycle["runtime_context"]["project"]!=grant["project"] or cycle["cycle_id"]!=grant["cycle_id"]
        or revision["scope_sha256"]!=grant["scope_sha256"] or grant["action"]!=ACTION):
        raise PermissionError("plan_review_scope_denied")
    require_pinned_revision(cycle,grant["revision_sha256"])
    receipt={"schema":SCHEMA,**{key:grant[key] for key in BIND},
             "grant_id":grant["grant_id"],"reviewer":grant["reviewer"],
             "expires_at":expiry(grant["expires_at"]).isoformat(),
             "grant_fingerprint":digest(grant),"operator_review_attested":True,
             "execution_approval":False,"execution_allowed":False,"grants_authority":False,
             "requires_current_grant_recheck":True,"plan_feasibility_verified":False}
    return {**receipt,"receipt_sha256":digest(receipt)}

def store_or_check(con, receipt, *, record, now):
    """Caller must hold a transaction and freshly authenticate the exact grant."""
    if (type(receipt) is not dict or receipt.get("schema")!=SCHEMA
        or receipt.get("receipt_sha256")!=digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})
        or receipt.get("operator_review_attested") is not True or receipt.get("execution_approval") is not False
        or receipt.get("execution_allowed") is not False or receipt.get("grants_authority") is not False
        or receipt.get("action")!=ACTION or receipt.get("project")!=PROJECT):
        raise PermissionError("plan_review_receipt_invalid")
    if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise PermissionError("plan_review_clock_unverified")
    if expiry(receipt["expires_at"])<=now:
        raise PermissionError("plan_review_grant_expired")
    if con.execute("SELECT 1 FROM cognitive_plan_review_revocations WHERE grant_id=?",
                   (receipt["grant_id"],)).fetchone():
        raise PermissionError("plan_review_grant_revoked")
    if con.execute("SELECT 1 FROM cognitive_plan_supersessions WHERE previous_cycle_id=?",
                   (receipt["cycle_id"],)).fetchone() is not None:
        raise PermissionError("plan_review_revision_superseded")
    existing=con.execute("SELECT receipt_json,cycle_id,revision_sha256 FROM cognitive_plan_review_approvals WHERE grant_id=?",
                         (receipt["grant_id"],)).fetchone()
    if existing is not None:
        if (canonical(json.loads(existing[0]))!=canonical(receipt)
            or (existing[1],existing[2])!=(receipt["cycle_id"],receipt["revision_sha256"])):
            raise PermissionError("plan_review_grant_reused_or_changed")
        return receipt
    if not record:
        raise PermissionError("plan_review_receipt_missing")
    con.execute("INSERT INTO cognitive_plan_review_approvals VALUES(?,?,?,?,?)",
        (receipt["grant_id"],receipt["cycle_id"],receipt["revision_sha256"],
         json.dumps(receipt,sort_keys=True),now.isoformat()))
    return receipt

def revoke(con,receipt,now):
    """Durably cancel a current, exact already-recorded review grant."""
    if not con.in_transaction or not isinstance(now,datetime) or now.tzinfo is None:
        raise PermissionError("plan_review_revocation_transaction_required")
    if receipt.get("receipt_sha256")!=digest({k:v for k,v in receipt.items() if k!="receipt_sha256"}):
        raise PermissionError("plan_review_revocation_receipt_invalid")
    row=con.execute("SELECT receipt_json,cycle_id,revision_sha256 FROM cognitive_plan_review_approvals WHERE grant_id=?",
        (receipt["grant_id"],)).fetchone()
    if row is None or canonical(json.loads(row[0]))!=canonical(receipt) or (row[1],row[2])!=(receipt["cycle_id"],receipt["revision_sha256"]):
        raise PermissionError("plan_review_revocation_original_missing")
    existing=con.execute("SELECT receipt_json FROM cognitive_plan_review_revocations WHERE grant_id=?",
        (receipt["grant_id"],)).fetchone()
    if existing:
        saved=json.loads(existing[0])
        if saved.get("revoke_sha256")!=digest({k:v for k,v in saved.items() if k!="revoke_sha256"}):
            raise ValueError("plan_review_revocation_receipt_changed")
        return saved
    material={"schema":"MSC-PLAN-REVIEW-REVOCATION-1.0","grant_id":receipt["grant_id"],
        "cycle_id":receipt["cycle_id"],"revision_sha256":receipt["revision_sha256"],
        "original_receipt_sha256":receipt["receipt_sha256"],"revoked_at":now.astimezone(timezone.utc).isoformat(),
        "review_grant_active":False,"execution_allowed":False,"grants_authority":False}
    result={**material,"revoke_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_plan_review_revocations VALUES(?,?,?,?,?)",
        (receipt["grant_id"],receipt["cycle_id"],receipt["revision_sha256"],
         json.dumps(result,sort_keys=True),material["revoked_at"]))
    return result
