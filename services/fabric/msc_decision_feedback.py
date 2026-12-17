"""PR37-145: immutable decision feedback and review-only adjustment proposals."""
import json
import math
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision

SCHEMA="MSC-DECISION-FEEDBACK-1.0"
DDL="""CREATE TABLE IF NOT EXISTS cognitive_decision_feedback_receipts(
    feedback_sha256 TEXT PRIMARY KEY,cycle_id TEXT NOT NULL REFERENCES cognitive_cycles(cycle_id),
    revision_sha256 TEXT NOT NULL,source_kind TEXT NOT NULL,source_sha256 TEXT NOT NULL,
    receipt_json TEXT NOT NULL,created_at TEXT NOT NULL,
    UNIQUE(cycle_id,source_kind,source_sha256));
CREATE INDEX IF NOT EXISTS idx_decision_feedback_cycle
    ON cognitive_decision_feedback_receipts(cycle_id,source_kind);"""

def persist(con,receipt,now):
    if not con.in_transaction:
        raise RuntimeError("decision_feedback_transaction_required")
    receipt={**receipt,"feedback_sha256":digest(receipt)}
    row=con.execute("""SELECT feedback_sha256,revision_sha256,receipt_json
        FROM cognitive_decision_feedback_receipts WHERE cycle_id=? AND source_kind=? AND source_sha256=?""",
        (receipt["cycle_id"],receipt["source_kind"],receipt["source_sha256"])).fetchone()
    if row:
        if row[0]!=receipt["feedback_sha256"] or row[1]!=receipt["revision_sha256"] or json.loads(row[2])!=receipt:
            raise ValueError("decision_feedback_receipt_mismatch")
        return receipt
    con.execute("INSERT INTO cognitive_decision_feedback_receipts VALUES(?,?,?,?,?,?,?)",
        (receipt["feedback_sha256"],receipt["cycle_id"],receipt["revision_sha256"],receipt["source_kind"],
         receipt["source_sha256"],json.dumps(receipt,sort_keys=True),now))
    return receipt

def base(cycle,kind,source):
    rev=verify_cycle_plan_revision(cycle)
    if not rev["declared"]:
        raise ValueError("decision_feedback_plan_missing")
    return {"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],
        "scope_sha256":rev["scope_sha256"],"source_kind":kind,"source_sha256":source,
        "native_effect_verified":False,"policy_changed":False,"learning_dispatched":False,
        "automatic_adjustment_allowed":False,"execution_allowed":False,"grants_authority":False}

def proposal(reason):
    return {"kind":"review_adjustment_proposal","reason":reason,"status":"proposed_only",
        "requires_independent_evidence":True,"requires_explicit_policy_approval":True,
        "parameter_change":None,"policy_changed":False}

def reported(con,cycle,feedback_id,score,now):
    if type(score) not in (int,float) or not math.isfinite(score) or not -1<=score<=1:
        raise ValueError("invalid_decision_feedback_score")
    material=base(cycle,"unverified_caller_report",digest(feedback_id))
    # Existing raw feedback is retained separately; do not inject it into
    # learning, memory or policy signals for a declared decision.
    return persist(con,{**material,"reported_score":score,"observed_projection_status":None,
        "verified_outcome":None,"prediction_error":None,"adjustment_proposal":
        proposal("negative_unverified_report_requires_investigation") if score<0 else None},now)

def observed(con,cycle,receipt,now):
    source=receipt.get("observation_sha256")
    if (type(source) is not str or source!=digest({k:v for k,v in receipt.items() if k!="observation_sha256"})
        or receipt.get("cycle_id")!=cycle["cycle_id"] or receipt.get("execution_confirmed") is not False
        or receipt.get("postcondition_verified") is not False):
        raise ValueError("decision_feedback_observation_invalid")
    material=base(cycle,"native_projection_observation",source)
    if receipt["revision_sha256"]!=material["revision_sha256"]:
        raise ValueError("decision_feedback_revision_mismatch")
    row=con.execute("""SELECT receipt_json FROM cognitive_effect_divergences
        WHERE cycle_id=? AND step_id=? AND observation_sha256=?""",
        (cycle["cycle_id"],receipt["step_id"],source)).fetchone()
    if row is None or json.loads(row[0])!=receipt:
        raise ValueError("decision_feedback_observation_missing")
    statuses=[r["status"] for r in receipt["targets"]]
    if not 1<=len(statuses)<=10 or any(s not in ("unknown","diverged","matched_projection") for s in statuses):
        raise ValueError("decision_feedback_target_status_invalid")
    expected="diverged" if "diverged" in statuses else "unknown" if "unknown" in statuses else "matched_projection_only"
    if receipt["status"]!=expected:
        raise ValueError("decision_feedback_status_mismatch")
    return persist(con,{**material,"step_id":receipt["step_id"],"target_count":len(statuses),
        "matched_projection_count":statuses.count("matched_projection"),
        "diverged_projection_count":statuses.count("diverged"),"unknown_projection_count":statuses.count("unknown"),
        "observed_projection_status":expected,"verified_outcome":None,"prediction_error":None,
        "adjustment_proposal":proposal("projection_discrepancy_requires_effect_reconciliation") if expected!="matched_projection_only" else None},now)
