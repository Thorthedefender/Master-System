"""PR37-116: bounded goal contention index and non-authorizing arbitration proposals."""
import re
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
