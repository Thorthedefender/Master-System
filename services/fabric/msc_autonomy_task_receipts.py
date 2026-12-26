"""Strict bounded task and lifecycle event receipts (PR37-158).

A valid digest cannot make unknown fields, duplicate keys, or inconsistent
authority claims part of the review-only task contract.
"""
import json
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_approval import ID,HEX,unique,expiry

SCHEMA="MSC-AUTONOMY-TASK-1.0"
MAX_RECEIPT=16384
COMMON={"schema","task_id","nomination_sha256","revision","reason","changed_at",
    "execution_allowed","grants_authority"}
TASK_FIELDS=COMMON|{"task_sha256","schedule_id","nomination_sequence","owner","project","action",
    "config_revision","config_sha256","mode_sha256","created_at","expires_at","native_worker_claimed",
    "actual_outcome_verified","state","last_event_sha256"}
EVENT_FIELDS=COMMON|{"event_sha256","from_state","to_state","previous_event_sha256"}

def reject_constant(_):
    raise ValueError("autonomy_task_nonfinite_json")

def is_digest(value):
    return type(value) is str and HEX.fullmatch(value) is not None

def valid_id(value):
    return type(value) is str and ID.fullmatch(value) is not None

def verify(raw,key,*,max_events):
    if type(raw) is not str or len(raw)>MAX_RECEIPT or key not in ("task_sha256","event_sha256"):
        raise ValueError("autonomy_task_receipt_limit_or_kind")
    try:
        r=json.loads(raw,object_pairs_hook=unique,parse_constant=reject_constant)
        if type(r) is not dict:
            raise ValueError()
        fields=TASK_FIELDS if key=="task_sha256" else EVENT_FIELDS
        if key=="task_sha256" and "dependency_sha256" in r:
            fields=fields|{"dependency_sha256"}
        elif key=="event_sha256":
            if r.get("reason")=="dependency_declared":
                fields=fields|{"dependency_sha256"}
            if r.get("reason")=="preauthorized_recovery_hold":
                fields=fields|{"recovery_grant_sha256"}
        if (set(r)!=fields or r["schema"]!=SCHEMA
            or r[key]!=digest({k:v for k,v in r.items() if k!=key})
            or r["execution_allowed"] is not False or r["grants_authority"] is not False
            or not is_digest(r["task_id"]) or not is_digest(r["nomination_sha256"])
            or type(r["revision"]) is not int or not 1<=r["revision"]<=max_events
            or not valid_id(r["reason"])):
            raise ValueError()
        expiry(r["changed_at"])
        if any(k in r and not is_digest(r[k]) for k in ("dependency_sha256","recovery_grant_sha256")):
            raise ValueError()
        if key=="task_sha256":
            if (not all(valid_id(r[k]) for k in ("schedule_id","owner","project","action","state"))
                or not all(is_digest(r[k]) for k in ("config_sha256","mode_sha256","last_event_sha256"))
                or type(r["nomination_sequence"]) is not int or not 1<=r["nomination_sequence"]<=1000000
                or type(r["config_revision"]) is not int or not 1<=r["config_revision"]<=256
                or r["native_worker_claimed"] is not False or r["actual_outcome_verified"] is not False):
                raise ValueError()
            expiry(r["created_at"]);expiry(r["expires_at"])
        elif (not valid_id(r["to_state"])
              or (r["from_state"] is not None and not valid_id(r["from_state"]))
              or (r["previous_event_sha256"] is not None and not is_digest(r["previous_event_sha256"]))):
            raise ValueError()
        return r
    except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
        raise ValueError("autonomy_task_receipt_invalid") from None
