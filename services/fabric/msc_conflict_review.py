"""PR37-063: operator-provisioned exact conflict review authorization.

An attested evidence reference is a review declaration, not source authentication.
No selected value, lane priority, or caller role header conveys authority.
"""
import hashlib
import hmac
import json
import os
import re
from datetime import datetime,timezone
from services.fabric.msc_context_budget import canonical

ENV="MSC_MASTER_CONFLICT_REVIEW_GRANTS"
SCHEMA="MSC-CONFLICT-REVIEW-1.0"
_HEX=re.compile(r"[0-9a-f]{64}\Z")
_ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}\Z")
_KEYS={"token_sha256","reviewer","conflict_id","cycle_id","snapshot_sha256",
       "candidate_sha256","evidence_sha256","evidence_ref","expires_at"}

def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def snapshot(conflict_id,cycle_id,key,candidates):
    return sha({"conflict_id":conflict_id,"cycle_id":cycle_id,"claim_key":key,
                "candidates":sorted(candidates,key=canonical)})

def _unique(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError("duplicate_grant_field")
        out[k]=v
    return out

def _policy(environ):
    raw=environ.get(ENV,"")
    if type(raw) is not str or not 1<=len(raw)<=65536:
        raise PermissionError("conflict_review_grant_required")
    try:
        rows=json.loads(raw,object_pairs_hook=_unique)
        if type(rows) is not list or not 1<=len(rows)<=64:
            raise ValueError()
        seen=set()
        for row in rows:
            if type(row) is not dict or set(row)!=_KEYS:
                raise ValueError()
            for k in ("token_sha256","snapshot_sha256","candidate_sha256","evidence_sha256"):
                if type(row[k]) is not str or not _HEX.fullmatch(row[k]): raise ValueError()
            for k in ("reviewer","conflict_id","cycle_id","evidence_ref"):
                if type(row[k]) is not str or not _ID.fullmatch(row[k]): raise ValueError()
            if row["token_sha256"] in seen: raise ValueError()
            seen.add(row["token_sha256"])
            expires=datetime.fromisoformat(row["expires_at"])
            if expires.tzinfo is None: raise ValueError()
        return rows
    except (ValueError,TypeError,OverflowError,RecursionError):
        raise PermissionError("conflict_review_policy_invalid") from None

def authorize(headers,*,environ=None,now=None):
    get_all=getattr(headers,"get_all",None)
    get=getattr(headers,"get",None)
    if callable(get_all):
        values=get_all("Authorization",[])
    elif callable(get):
        value=get("Authorization")
        values=[] if value is None else [value]
    else:
        raise PermissionError("conflict_review_grant_required")
    if type(values) not in (list,tuple) or len(values)!=1 or type(values[0]) is not str or not values[0].startswith("Bearer "):
        raise PermissionError("conflict_review_grant_required")
    token=values[0][7:]
    if not 32<=len(token)<=512 or not token.isascii() or any(not 33<=ord(c)<=126 for c in token):
        raise PermissionError("conflict_review_grant_required")
    digest=hashlib.sha256(token.encode("ascii")).hexdigest()
    if now is None:
        now=datetime.now(timezone.utc)
    if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise PermissionError("conflict_review_time_invalid")
    matches=[r for r in _policy(os.environ if environ is None else environ)
             if hmac.compare_digest(r["token_sha256"],digest)]
    if len(matches)!=1 or datetime.fromisoformat(matches[0]["expires_at"])<=now:
        raise PermissionError("conflict_review_grant_required")
    return matches[0]

def review(row,candidates,body,grant):
    if type(body) is not dict or set(body)!={"conflict_id","snapshot_sha256","candidate_sha256","evidence","notes"}:
        raise ValueError("invalid_conflict_review")
    if body["conflict_id"]!=grant["conflict_id"] or row["conflict_id"]!=grant["conflict_id"] or row["cycle_id"]!=grant["cycle_id"]:
        raise PermissionError("conflict_review_scope_denied")
    if datetime.fromisoformat(grant["expires_at"])<=datetime.now(timezone.utc):
        raise PermissionError("conflict_review_grant_expired")
    current=snapshot(row["conflict_id"],row["cycle_id"],row["claim_key"],candidates)
    if body["snapshot_sha256"]!=current or grant["snapshot_sha256"]!=current:
        raise ValueError("conflict_review_snapshot_changed")
    if row["status"]!="open":
        raise ValueError("conflict_review_not_open")
    if body["candidate_sha256"]!=grant["candidate_sha256"]:
        raise PermissionError("conflict_review_candidate_denied")
    chosen=[c for c in candidates if sha(c)==grant["candidate_sha256"]]
    if len(chosen)!=1 or chosen[0].get("value") is None:
        raise ValueError("conflict_review_candidate_unavailable")
    evidence=body["evidence"]
    if (type(evidence) is not dict or set(evidence)!={"reference","claim_key","candidate_sha256","statement"}
            or evidence["reference"]!=grant["evidence_ref"] or evidence["claim_key"]!=row["claim_key"]
            or evidence["candidate_sha256"]!=grant["candidate_sha256"]
            or type(evidence["statement"]) is not str or not 1<=len(evidence["statement"].strip())<=4000 or len(evidence["statement"])>4000
            or sha(evidence)!=grant["evidence_sha256"]):
        raise ValueError("conflict_review_evidence_not_attested")
    if type(body["notes"]) is not str or not 1<=len(body["notes"].strip())<=4000 or len(body["notes"])>4000:
        raise ValueError("conflict_review_rationale_required")
    return {"schema":SCHEMA,"reviewer":grant["reviewer"],"snapshot_sha256":current,
            "candidate_sha256":grant["candidate_sha256"],"evidence_sha256":grant["evidence_sha256"],
            "evidence_ref":grant["evidence_ref"],"selected_value":chosen[0]["value"],
            "notes":body["notes"],"mode":"operator_attested_scoped_review",
            "source_truth_verified":False,"authoritative_state_mutated":False,
            "automatic_winner_selected":False,"grants_authority":False}
