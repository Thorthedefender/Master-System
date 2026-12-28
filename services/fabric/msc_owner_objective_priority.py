"""PR37-109: server-designated owner objectives, bound to current review grants.

A review credential alone does not designate an owner objective. A separate
server-side policy binds that exact credential to the immutable objective and
revision. This grants priority for review only, not access or execution.
"""
import json
import os
from datetime import datetime
from services.fabric.msc_plan_approval import ID,HEX,expiry,unique
from services.fabric.msc_goal_normalization import digest

ENV="MSC_MASTER_OWNER_OBJECTIVE_PRIORITIES"
SCHEMA="MSC-OWNER-OBJECTIVE-PRIORITY-1.0"
FIELDS={"cycle_id","revision_sha256","scope_sha256","objective_sha256","review_grant_fingerprint","expires_at"}
HASH_FIELDS=FIELDS-{"cycle_id","expires_at"}
SAFETY=frozenset({"constraint","conflict","context_authority","intent","temporal","numerical",
    "termination","identity","goal_arbitration"})
KEYS={"schema","tier","reason","owner_objective_authenticated","owner_designation_sha256",
    "objective_sha256","policy_sha256","safety_remediation","execution_allowed","grants_authority"}

def policy(environ=None):
    raw=(os.environ if environ is None else environ).get(ENV,"[]")
    try:
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>64:
            raise ValueError()
        seen=set()
        for r in rows:
            if (type(r) is not dict or set(r)!=FIELDS or type(r["cycle_id"]) is not str
                or not ID.fullmatch(r["cycle_id"]) or any(type(r[k]) is not str or not HEX.fullmatch(r[k]) for k in HASH_FIELDS)):
                raise ValueError()
            expiry(r["expires_at"])
            key=(r["cycle_id"],r["revision_sha256"],r["review_grant_fingerprint"])
            if key in seen:
                raise ValueError()
            seen.add(key)
        return sorted(rows,key=lambda r:(r["cycle_id"],r["revision_sha256"],r["review_grant_fingerprint"]))
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise PermissionError("owner_objective_priority_policy_invalid") from None

def classify(cycle,revision,review,now,*,environ=None):
    if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise PermissionError("owner_objective_priority_clock_invalid")
    if (review.get("operator_review_attested") is not True or review.get("execution_approval") is not False
        or review.get("grants_authority") is not False or review.get("execution_allowed") is not False
        or review.get("cycle_id")!=cycle["cycle_id"] or review.get("revision_sha256")!=revision["revision_sha256"]
        or review.get("scope_sha256")!=revision["scope_sha256"] or revision["scope_admitted"] is not True
        or expiry(review["expires_at"])<=now):
        raise PermissionError("owner_objective_priority_review_binding_invalid")
    rows=policy(environ)
    ev=cycle["evidence"]
    normalized=ev["normalized_goal"]
    explicit=normalized.get("explicit") is True and normalized.get("scope_admission_checked") is True
    categories={r["category"] for r in ev["missing_information"]["checklist"]}
    safety=bool(categories & SAFETY)
    # Universal missing effect/rollback/evidence proofs are review holds,
    # not by themselves urgent safety incidents. Otherwise every declared
    # graph would be tier zero and the owner priority would be unreachable.
    # This classification changes no underlying hold or feasibility result.
    for key in ("constraint_verification","numerical_verification","temporal_verification"):
        receipt=ev.get(key)
        if receipt is not None and (type(receipt) is not dict or receipt.get("review_hold") is not False):
            safety=True
    risk=ev.get("plan_risk") or {}
    for step in risk.get("steps",[]):
        if step["minimum_known_tier"] in ("high","critical") or step["catalog_effect"]!="declared_read":
            safety=True
    scope=ev.get("decision_scope") or {}
    if set(scope.get("blockers",[])) & {"declared_record_cap_exceeded","scope_not_admitted","requested_records_not_retained_or_admitted"}:
        safety=True
    sufficiency=ev.get("evidence_sufficiency") or {}
    if sufficiency.get("impact_tier") in ("high_impact","unknown") and sufficiency.get("review_hold") is not False:
        safety=True
    if normalized.get("effect")=="write_requested":
        safety=True
    binding={"cycle_id":cycle["cycle_id"],"revision_sha256":revision["revision_sha256"],
        "scope_sha256":revision["scope_sha256"],"objective_sha256":revision["objective_sha256"],
        "review_grant_fingerprint":review["grant_fingerprint"]}
    matches=[r for r in rows if all(r[k]==v for k,v in binding.items())
        and now<expiry(r["expires_at"])<=expiry(review["expires_at"])]
    designated=explicit and len(matches)==1
    if safety:
        tier,reason=0,"safety_remediation"
    elif designated:
        tier,reason=1,"authenticated_owner_objective"
    elif explicit:
        tier,reason=2,"admitted_objective"
    else:
        tier,reason=3,"discretionary_review"
    return {"schema":SCHEMA,"tier":tier,"reason":reason,"owner_objective_authenticated":designated,
        "owner_designation_sha256":digest(matches[0]) if designated else None,
        "objective_sha256":revision["objective_sha256"],"policy_sha256":digest(rows),
        "safety_remediation":safety,"execution_allowed":False,"grants_authority":False}

def verify(receipt):
    if (type(receipt) is not dict or set(receipt)!=KEYS or receipt["schema"]!=SCHEMA
        or type(receipt["tier"]) is not int or receipt["tier"] not in range(4)
        or type(receipt["owner_objective_authenticated"]) is not bool or type(receipt["safety_remediation"]) is not bool
        or receipt["execution_allowed"] is not False or receipt["grants_authority"] is not False
        or any(type(receipt[k]) is not str or not HEX.fullmatch(receipt[k]) for k in ("objective_sha256","policy_sha256"))):
        raise ValueError("owner_objective_priority_receipt_invalid")
    tier=receipt["tier"]
    owner=receipt["owner_objective_authenticated"]
    pin=receipt["owner_designation_sha256"]
    if ((owner and (type(pin) is not str or not HEX.fullmatch(pin))) or (not owner and pin is not None)
        or receipt["safety_remediation"]!=(tier==0) or (tier==1 and not owner) or (tier>=2 and owner)
        or receipt["reason"]!=("safety_remediation","authenticated_owner_objective","admitted_objective","discretionary_review")[tier]):
        raise ValueError("owner_objective_priority_receipt_invalid")
    return receipt
