"""PR37-149: redacted current local decision status, not an authorization API."""
import json
import sqlite3
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_plan_approval import policy,expiry,unique
from services.fabric.msc_decision_validity import current
from services.fabric import msc_plan_cancellation as cancellation, msc_plan_pause as pause
from services.fabric import msc_decision_rejections as rejections, msc_decision_corrections as corrections
from services.fabric.msc_plan_checkpoints import load,recovery

SCHEMA="MSC-DECISION-TIMELINE-1.0"

def unavailable():
    return {"schema":SCHEMA,"status":"unavailable","current_local_snapshot":False,
        "execution_allowed":False,"actual_outcome_verified":False,"grants_authority":False}

def sealed(raw,key):
    if type(raw) is not str or len(raw)>131072:
        raise ValueError("timeline_receipt_limit")
    r=json.loads(raw,object_pairs_hook=unique)
    if (type(r) is not dict or r.get(key)!=digest({k:v for k,v in r.items() if k!=key})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False):
        raise ValueError("timeline_receipt_mismatch")
    return r

def project(con,cycle,now,*,environ):
    ev=cycle.get("evidence",{})
    if not ev.get("plan_graph",{}).get("declared"):
        return {**unavailable(),"status":"no_explicit_plan"}
    # Keep all local lifecycle and evidence reads in one SQLite snapshot.
    # Never commit or roll back a caller-owned transaction.
    owned=not con.in_transaction
    try:
        if owned:
            con.execute("BEGIN")
        return _project(con,cycle,now,environ)
    except (ValueError,TypeError,KeyError,AttributeError,PermissionError,OverflowError,sqlite3.Error):
        return unavailable()
    finally:
        if owned and con.in_transaction:
            con.rollback()

def local_source_status(con,cycle):
    """Read only the local withdrawal fence, not live provider data or grants."""
    from services.fabric import msc_source_withdrawal as withdrawal
    from services.fabric.msc_context_manifest import ContextHold
    ev=cycle["evidence"]
    deps=ev.get("source_dependencies")
    if deps is None:
        return "unavailable"
    try:
        withdrawal.verify_cycle_registry(con,cycle["cycle_id"],deps,ev.get("domain_adapter",{}),ev.get("source_dependency_registry"))
    except ContextHold as exc:
        return "withdrawn" if "native_source_explicitly_withdrawn" in exc.gaps else "unavailable"
    except (ValueError,TypeError,KeyError,sqlite3.Error):
        return "unavailable"
    return "no_local_withdrawal_detected"

def _project(con,cycle,now,environ):
    rev=verify_cycle_plan_revision(cycle)
    cid=cycle["cycle_id"]
    if rev["scope_admitted"] is not True:
        return unavailable()
    graph=cycle["evidence"]["plan_graph"]
    order=graph["order"]
    steps={s["id"]:s for s in graph["steps"]}
    if type(order) is not list or not 1<=len(order)<=32 or len(order)!=len(steps) or set(order)!=set(steps):
        raise ValueError("timeline_graph_invalid")
    aliases={key:i+1 for i,key in enumerate(order)}
    required=set(graph["required_closure"])
    if len(required)!=len(graph["required_closure"]) or not required<=set(steps) or len(steps)!=len(graph["steps"]):
        raise ValueError("timeline_graph_invalid")
    for key in order:
        deps=steps[key]["depends_on"]
        if len(deps)!=len(set(deps)) or any(d not in aliases or aliases[d]>=aliases[key] for d in deps):
            raise ValueError("timeline_dependency_invalid")
    ev=cycle["evidence"]
    valid=ev.get("decision_validity")
    validity=current(valid,now)["status"] if valid else "unknown"
    denied=rejections.matching(con,cycle) is not None
    cancelled=cancellation.get(con,cid)
    if cancelled:
        cancellation.verify_cleanup(con,cancelled)
    paused,resumed=pause.latest(con,cid)
    corrected=corrections.verified_chain(con,cid)
    superseded=con.execute("SELECT previous_cycle_id,current_cycle_id,supersession_sha256,receipt_json FROM cognitive_plan_supersessions WHERE previous_cycle_id=?",(cid,)).fetchone()
    if superseded:
        if type(superseded[3]) is not str or len(superseded[3])>131072:
            raise ValueError("timeline_supersession_limit")
        r=json.loads(superseded[3],object_pairs_hook=unique)
        material={k:v for k,v in r.items() if k not in ("selective_replan","supersession_sha256")}
        if r.get("supersession_sha256")!=superseded[2] or digest(material)!=superseded[2] or r.get("previous_cycle_id")!=cid or r.get("current_cycle_id")!=superseded[1]:
            raise ValueError("timeline_supersession_invalid")
    recorded=con.execute("SELECT grant_id,revision_sha256,receipt_json FROM cognitive_plan_review_approvals WHERE cycle_id=? LIMIT 65",(cid,)).fetchall()
    if len(recorded)>64:
        raise ValueError("timeline_approval_budget")
    configured={g["grant_id"]:g for g in policy(environ)}
    current_count=0
    revoked_count=0
    for grant_id,revision,raw in recorded:
        r=sealed(raw,"receipt_sha256")
        if (r["grant_id"]!=grant_id or r["cycle_id"]!=cid or r["revision_sha256"]!=revision
            or r["scope_sha256"]!=rev["scope_sha256"] or r.get("operator_review_attested") is not True
            or r.get("execution_approval") is not False or r.get("grants_authority") is not False
            or r.get("schema")!="MSC-PLAN-REVIEW-1.0" or r.get("execution_allowed") is not False):
            raise ValueError("timeline_approval_invalid")
        revocation=con.execute("SELECT cycle_id,revision_sha256,receipt_json,revoked_at FROM cognitive_plan_review_revocations WHERE grant_id=?",(grant_id,)).fetchone()
        revoked=revocation is not None
        if revoked:
            rr=sealed(revocation[2],"revoke_sha256")
            if (tuple(revocation[:2])!=(cid,revision) or rr.get("schema")!="MSC-PLAN-REVIEW-REVOCATION-1.0"
                or (rr.get("grant_id"),rr.get("cycle_id"),rr.get("revision_sha256"))!=(grant_id,cid,revision)
                or rr.get("original_receipt_sha256")!=r["receipt_sha256"] or rr.get("review_grant_active") is not False
                or rr.get("grants_authority") is not False or expiry(rr["revoked_at"])!=expiry(revocation[3])
                or expiry(rr["revoked_at"])>now):
                raise ValueError("timeline_revocation_binding_invalid")
            revoked_count+=1
        grant=configured.get(grant_id)
        if not revoked and revision==rev["revision_sha256"] and grant and digest(grant)==r["grant_fingerprint"] and expiry(grant["expires_at"])==expiry(r["expires_at"]) and expiry(r["expires_at"])>now:
            current_count+=1
    deferred=con.execute("SELECT status,receipt_json FROM cognitive_deferred_decisions WHERE cycle_id=?",(cid,)).fetchone()
    queue=None
    if deferred:
        queue=deferred[0]
        r=sealed(deferred[1],"receipt_sha256")
        if queue not in ("waiting","expired","review_requested","superseded") or r["cycle_id"]!=cid or r["revision_sha256"]!=rev["revision_sha256"]:
            raise ValueError("timeline_deferred_invalid")
        if queue=="waiting" and expiry(r["expires_at"])<=now:
            queue="expired"
    state=recovery(con,cycle) if load(con,cycle) is not None else None
    uncertain=set(state["reconciliation_held_steps"]) if state else set()
    source_status=local_source_status(con,cycle)
    from services.fabric import msc_decision_feedback as feedback
    inventory={"status":"unavailable","native_outcome_verified":False,"policy_changed":False}
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cognitive_decision_feedback_receipts'").fetchone():
        inventory=feedback.review_inventory(con,cycle)
    status=("cancelled" if cancelled else "corrected" if corrected else "superseded" if superseded else
            "denied" if denied else "paused" if paused and not resumed else
            "source_withdrawn" if source_status=="withdrawn" else "expired" if validity=="expired" else "reconciliation_held" if uncertain else
            "deferred" if queue=="waiting" else "review_held")
    if not uncertain<=set(steps):
        raise ValueError("timeline_checkpoint_invalid")
    return {"schema":SCHEMA,"status":status,"current_local_snapshot":True,
        "revision_sha256":rev["revision_sha256"],"validity":validity,"deferred_status":queue,
        "review_record_count":len(recorded),"configured_unexpired_review_count":current_count,"revoked_review_count":revoked_count,
        "local_snapshot_atomic":True,"reviewer_authenticated_now":False,"pause_generation":paused["generation"] if paused else None,
        "verified_correction_link_count":len(corrected),"correction_terminal_current_verified":False,
        "steps":[{"number":aliases[k],"mandatory":k in required,
            "prerequisites":[aliases[d] for d in steps[k]["depends_on"]],
            "status":"reconciliation_held" if k in uncertain else "not_verified"} for k in order],
        "native_verified_completed_count":0,"actual_outcome_verified":False,
        "feedback_inventory":inventory,"local_source_withdrawal_status":source_status,"current_source_revalidated":False,"execution_allowed":False,"grants_authority":False}
