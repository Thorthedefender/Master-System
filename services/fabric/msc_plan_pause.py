"""PR37-142: persistent pause/review-resume journal, no dispatch permission."""
import json
from services.fabric.msc_plan_timing import instant
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_plan_checkpoints import initialize,recovery
from services.fabric.msc_plan_cancellation import require_active as require_not_cancelled

SCHEMA="MSC-PLAN-PAUSE-1.0"
MAX_GENERATIONS=32
DDL="""CREATE TABLE IF NOT EXISTS cognitive_plan_pauses(
    cycle_id TEXT NOT NULL REFERENCES cognitive_cycles(cycle_id),
    generation INTEGER NOT NULL CHECK(generation BETWEEN 1 AND 32),
    revision_sha256 TEXT NOT NULL,pause_json TEXT NOT NULL,resume_json TEXT,
    PRIMARY KEY(cycle_id,generation));"""

def sealed(receipt,key):
    return {**receipt,key:digest(receipt)}

def verify(r,key):
    if (type(r) is not dict or r.get("schema")!=SCHEMA
        or r.get(key)!=digest({k:v for k,v in r.items() if k!=key})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False):
        raise ValueError("plan_pause_receipt_mismatch")
    return r

def latest(con,cycle_id):
    rows=con.execute("SELECT generation,revision_sha256,pause_json,resume_json FROM cognitive_plan_pauses WHERE cycle_id=? ORDER BY generation LIMIT 33",(cycle_id,)).fetchall()
    if len(rows)>MAX_GENERATIONS:
        raise ValueError("plan_pause_generation_budget")
    previous=None
    previous_time=None
    previous_binding=None
    for n,row in enumerate(rows,1):
        generation,revision,raw,resume_raw=row
        p=verify(json.loads(raw),"pause_sha256")
        if set(p)!={"schema","cycle_id","generation","revision_sha256","scope_sha256","previous_resume_sha256","review_receipt_sha256","checkpoint_sha256","uncertain_steps","status","paused_at","external_worker_pause_verified","execution_allowed","grants_authority","pause_sha256"}:
            raise ValueError("plan_pause_receipt_fields_invalid")
        if (type(p["generation"]) is not int or generation!=n or p["generation"]!=n or p["cycle_id"]!=cycle_id
            or p["revision_sha256"]!=revision or p["previous_resume_sha256"]!=previous
            or p.get("status")!="paused" or p.get("external_worker_pause_verified") is not False
            or (previous_binding is not None and previous_binding!=(revision,p["scope_sha256"]))):
            raise ValueError("plan_pause_chain_mismatch")
        paused_at=instant(p["paused_at"])
        if previous_time is not None and paused_at<previous_time:
            raise ValueError("plan_pause_clock_regressed")
        ids=p["uncertain_steps"]
        if type(ids) is not list or len(ids)>32 or any(type(k) is not str or not k for k in ids) or ids!=sorted(set(ids)):
            raise ValueError("plan_pause_uncertainty_invalid")
        r=None
        if resume_raw is not None:
            r=verify(json.loads(resume_raw),"resume_sha256")
            if set(r)!={"schema","cycle_id","generation","revision_sha256","pause_sha256","review_receipt_sha256","checkpoint_sha256","status","resumed_at","external_execution_resumed","execution_allowed","grants_authority","resume_sha256"}:
                raise ValueError("plan_resume_receipt_fields_invalid")
            if (type(r["generation"]) is not int or r["pause_sha256"]!=p["pause_sha256"] or r["generation"]!=n or r["cycle_id"]!=cycle_id
                or r["revision_sha256"]!=revision or r["status"]!="review_resumed"
                or r.get("external_execution_resumed") is not False or r.get("checkpoint_sha256")!=p["checkpoint_sha256"]
                or ids or instant(r["resumed_at"])<paused_at):
                raise ValueError("plan_resume_binding_mismatch")
        if n<len(rows) and r is None:
            raise ValueError("plan_pause_chain_unresolved")
        previous=r["resume_sha256"] if r else None
        previous_time=instant(r["resumed_at"]) if r else paused_at
        previous_binding=(revision,p["scope_sha256"])
    return (p,r) if rows else (None,None)

def require_unpaused(con,cycle_id):
    p,r=latest(con,cycle_id)
    if p is not None and r is None:
        raise PermissionError("plan_paused")

def binding(cycle,review):
    rev=verify_cycle_plan_revision(cycle)
    if (not rev["declared"] or rev["scope_admitted"] is not True
        or review["cycle_id"]!=cycle["cycle_id"] or review["revision_sha256"]!=rev["revision_sha256"]
        or review["scope_sha256"]!=rev["scope_sha256"]
        or review["operator_review_attested"] is not True or review["execution_approval"] is not False):
        raise PermissionError("plan_pause_binding_denied")
    return rev

def atomic_transition(con,cycle,apply,*,resume=False):
    if not con.in_transaction:
        raise RuntimeError("plan_pause_transaction_required")
    con.execute("SAVEPOINT plan_pause_transition")
    try:
        receipt=apply()
        require_not_cancelled(con,cycle["cycle_id"])
        p,r=latest(con,cycle["cycle_id"])
        if (r if resume else p)!=receipt or digest(recovery(con,cycle))!=receipt["checkpoint_sha256"]:
            raise ValueError("plan_pause_write_postcondition")
    except BaseException:
        con.execute("ROLLBACK TO plan_pause_transition")
        con.execute("RELEASE plan_pause_transition")
        raise
    con.execute("RELEASE plan_pause_transition")
    return receipt

def pause(con,cycle,review,now):
    return atomic_transition(con,cycle,lambda:_pause(con,cycle,review,now))

def resume(con,cycle,review,expected_pause_sha256,now):
    return atomic_transition(con,cycle,lambda:_resume(con,cycle,review,expected_pause_sha256,now),resume=True)

def _pause(con,cycle,review,now):
    if not con.in_transaction:
        raise RuntimeError("plan_pause_transaction_required")
    require_not_cancelled(con,cycle["cycle_id"])
    rev=binding(cycle,review)
    cid=cycle["cycle_id"]
    for table,column in (("cognitive_plan_supersessions","previous_cycle_id"),
                         ("cognitive_decision_corrections","previous_cycle_id")):
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone() and con.execute(
                f"SELECT 1 FROM {table} WHERE {column}=?",(cid,)).fetchone():
            raise PermissionError("plan_resume_revision_retired")
    p,r=latest(con,cid)
    instant(now.isoformat())
    if p is not None and (p["revision_sha256"]!=rev["revision_sha256"] or p["scope_sha256"]!=rev["scope_sha256"]
        or now<instant(r["resumed_at"] if r else p["paused_at"])):
        raise PermissionError("plan_pause_history_binding_changed")
    if p is not None and r is None:
        if p["review_receipt_sha256"]!=review["receipt_sha256"] or p["revision_sha256"]!=rev["revision_sha256"]:
            raise PermissionError("plan_pause_binding_changed")
        # Do not replay a stale checkpoint as if it still described the pause.
        state=recovery(con,cycle)
        if digest(state)!=p["checkpoint_sha256"]:
            raise PermissionError("plan_pause_checkpoint_changed")
        return p
    n=1 if p is None else p["generation"]+1
    if n>MAX_GENERATIONS:
        raise ValueError("plan_pause_generation_budget")
    state=initialize(con,cycle,now)
    receipt=sealed({"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"generation":n,
        "revision_sha256":rev["revision_sha256"],"scope_sha256":rev["scope_sha256"],
        "previous_resume_sha256":r["resume_sha256"] if r else None,
        "review_receipt_sha256":review["receipt_sha256"],"checkpoint_sha256":digest(state),
        "uncertain_steps":sorted(x["step_id"] for x in state["uncertainties"]),
        "status":"paused","paused_at":now.isoformat(),"external_worker_pause_verified":False,
        "execution_allowed":False,"grants_authority":False},"pause_sha256")
    con.execute("INSERT INTO cognitive_plan_pauses VALUES(?,?,?,?,NULL)",
        (cycle["cycle_id"],n,rev["revision_sha256"],json.dumps(receipt,sort_keys=True)))
    return receipt

def _resume(con,cycle,review,expected_pause_sha256,now):
    """Caller must freshly authorize exact grant and revalidate native sources.
    Reopening review never resumes external execution.
    """
    if not con.in_transaction:
        raise RuntimeError("plan_pause_transaction_required")
    require_not_cancelled(con,cycle["cycle_id"])
    rev=binding(cycle,review)
    p,r=latest(con,cycle["cycle_id"])
    if (p is None or p["pause_sha256"]!=expected_pause_sha256
        or p["revision_sha256"]!=rev["revision_sha256"] or p["scope_sha256"]!=rev["scope_sha256"]):
        raise PermissionError("plan_resume_checkpoint_mismatch")
    instant(now.isoformat())
    if now<instant(r["resumed_at"] if r else p["paused_at"]):
        raise PermissionError("plan_resume_clock_regressed")
    state=recovery(con,cycle)
    if (state["uncertainties"] or state["reconciliation_held_steps"] or digest(state)!=p["checkpoint_sha256"]
        or state.get("verified_completed_steps",[])!=[] or state.get("execution_allowed",False) is not False
        or state.get("automatic_retry_allowed",False) is not False):
        raise PermissionError("plan_resume_reconciliation_required")
    if r is not None:
        if r["review_receipt_sha256"]!=review["receipt_sha256"]:
            raise PermissionError("plan_resume_grant_changed")
        return r
    receipt=sealed({"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"generation":p["generation"],
        "revision_sha256":rev["revision_sha256"],"pause_sha256":p["pause_sha256"],
        "review_receipt_sha256":review["receipt_sha256"],"checkpoint_sha256":digest(state),
        "status":"review_resumed","resumed_at":now.isoformat(),"external_execution_resumed":False,
        "execution_allowed":False,"grants_authority":False},"resume_sha256")
    if con.execute("UPDATE cognitive_plan_pauses SET resume_json=? WHERE cycle_id=? AND generation=? AND resume_json IS NULL",
        (json.dumps(receipt,sort_keys=True),cycle["cycle_id"],p["generation"])).rowcount!=1:
        raise ValueError("plan_resume_conflict")
    return receipt
