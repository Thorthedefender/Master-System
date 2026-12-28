"""PR37-145: immutable decision feedback and review-only adjustment proposals."""
import json
import math
from services.fabric.msc_effect_divergence import SCHEMA as OBSERVATION_SCHEMA,HEX,verify_observation
from services.fabric.msc_plan_checkpoints import load as load_checkpoints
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
    con.execute("SAVEPOINT decision_feedback_write")
    try:
        result=_persist(con,receipt,now)
    except BaseException:
        con.execute("ROLLBACK TO decision_feedback_write")
        con.execute("RELEASE decision_feedback_write")
        raise
    con.execute("RELEASE decision_feedback_write")
    return result

def _persist(con,receipt,now):
    if not con.in_transaction:
        raise RuntimeError("decision_feedback_transaction_required")
    if any(receipt.get(k) is not False for k in ("native_effect_verified","policy_changed","learning_dispatched","automatic_adjustment_allowed","execution_allowed","grants_authority")) or receipt.get("verified_outcome") is not None or receipt.get("prediction_error") is not None:
        raise ValueError("decision_feedback_authority_invalid")
    from services.fabric.msc_plan_timing import instant
    at=instant(now)
    receipt={**receipt,"feedback_sha256":digest(receipt)}
    row=con.execute("""SELECT feedback_sha256,revision_sha256,receipt_json,created_at
        FROM cognitive_decision_feedback_receipts WHERE cycle_id=? AND source_kind=? AND source_sha256=?""",
        (receipt["cycle_id"],receipt["source_kind"],receipt["source_sha256"])).fetchone()
    if row:
        if row[0]!=receipt["feedback_sha256"] or row[1]!=receipt["revision_sha256"] or json.loads(row[2])!=receipt:
            raise ValueError("decision_feedback_receipt_mismatch")
        if instant(row[3])>at:
            raise PermissionError("decision_feedback_clock_regressed")
        return receipt
    if con.execute("SELECT COUNT(*) FROM cognitive_decision_feedback_receipts WHERE cycle_id=?",(receipt["cycle_id"],)).fetchone()[0]>=128:
        raise PermissionError("decision_feedback_inventory_capacity")
    con.execute("INSERT INTO cognitive_decision_feedback_receipts VALUES(?,?,?,?,?,?,?)",
        (receipt["feedback_sha256"],receipt["cycle_id"],receipt["revision_sha256"],receipt["source_kind"],
         receipt["source_sha256"],json.dumps(receipt,sort_keys=True),now))
    saved=con.execute("SELECT feedback_sha256,revision_sha256,receipt_json,created_at FROM cognitive_decision_feedback_receipts WHERE cycle_id=? AND source_kind=? AND source_sha256=?",(receipt["cycle_id"],receipt["source_kind"],receipt["source_sha256"])).fetchone()
    if saved is None or saved[0]!=receipt["feedback_sha256"] or saved[1]!=receipt["revision_sha256"] or json.loads(saved[2])!=receipt or instant(saved[3])!=at:
        raise ValueError("decision_feedback_write_postcondition")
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
    if type(feedback_id) is not str or not 1<=len(feedback_id)<=160:
        raise ValueError("invalid_decision_feedback_id")
    if type(score) not in (int,float) or not -1<=score<=1 or not math.isfinite(score):
        raise ValueError("invalid_decision_feedback_score")
    material=base(cycle,"unverified_caller_report",digest(feedback_id))
    # Existing raw feedback is retained separately; do not inject it into
    # learning, memory or policy signals for a declared decision.
    return persist(con,{**material,"reported_score":score,"observed_projection_status":None,
        "verified_outcome":None,"prediction_error":None,"adjustment_proposal":
        proposal("negative_unverified_report_requires_investigation") if score<0 else None},now)

def observation_material(con,cycle,receipt):
    source=receipt.get("observation_sha256")
    if (receipt.get("schema")!=OBSERVATION_SCHEMA or type(source) is not str or source!=digest({k:v for k,v in receipt.items() if k!="observation_sha256"})
        or receipt.get("cycle_id")!=cycle["cycle_id"] or receipt.get("execution_confirmed") is not False
        or receipt.get("postcondition_verified") is not False or receipt.get("review_hold") is not True
        or any(receipt.get(k) is not False for k in ("execution_allowed","grants_authority","independent_effect_adapter_available","automatic_progression_allowed"))):
        raise ValueError("decision_feedback_observation_invalid")
    material=base(cycle,"native_projection_observation",source)
    if receipt["revision_sha256"]!=material["revision_sha256"]:
        raise ValueError("decision_feedback_revision_mismatch")
    row=con.execute("""SELECT receipt_json FROM cognitive_effect_divergences
        WHERE cycle_id=? AND step_id=? AND observation_sha256=?""",
        (cycle["cycle_id"],receipt["step_id"],source)).fetchone()
    if row is None or json.loads(row[0])!=receipt:
        raise ValueError("decision_feedback_observation_missing")
    # A resealed observation is not evidence of the original intended effect.
    # Reuse the native checkpoint verifier and immutable target contract.
    checkpoints=load_checkpoints(con,cycle)
    bases=[b for b in (checkpoints or []) if b["step_id"]==receipt["step_id"]]
    if len(bases)!=1:
        raise ValueError("decision_feedback_checkpoint_missing")
    verify_observation(cycle,bases[0],receipt)
    targets=receipt["targets"]
    if type(targets) is not list or not 1<=len(targets)<=10:
        raise ValueError("decision_feedback_target_status_invalid")
    seen=set()
    for target in targets:
        key=target.get("target_sha256");expected=target.get("expected_projection_sha256");actual=target.get("observed_projection_sha256")
        if (type(key) is not str or not HEX.fullmatch(key) or key in seen or type(expected) is not str or not HEX.fullmatch(expected)
            or (actual is not None and (type(actual) is not str or not HEX.fullmatch(actual)))
            or target.get("status")!=("unknown" if actual is None else "matched_projection" if actual==expected else "diverged")):
            raise ValueError("decision_feedback_target_status_invalid")
        seen.add(key)
    statuses=[r["status"] for r in targets]
    if not 1<=len(statuses)<=10 or any(s not in ("unknown","diverged","matched_projection") for s in statuses):
        raise ValueError("decision_feedback_target_status_invalid")
    expected="diverged" if "diverged" in statuses else "unknown" if "unknown" in statuses else "matched_projection_only"
    if receipt["status"]!=expected:
        raise ValueError("decision_feedback_status_mismatch")
    return {**material,"step_id":receipt["step_id"],"target_count":len(statuses),
        "matched_projection_count":statuses.count("matched_projection"),
        "diverged_projection_count":statuses.count("diverged"),"unknown_projection_count":statuses.count("unknown"),
        "observed_projection_status":expected,"verified_outcome":None,"prediction_error":None,
        "adjustment_proposal":proposal("projection_discrepancy_requires_effect_reconciliation") if expected!="matched_projection_only" else None}


def observed(con,cycle,receipt,now):
    from services.fabric.msc_plan_timing import instant
    material=observation_material(con,cycle,receipt)
    row=con.execute("SELECT created_at FROM cognitive_effect_divergences WHERE cycle_id=? AND step_id=? AND observation_sha256=?",(cycle["cycle_id"],receipt["step_id"],receipt["observation_sha256"])).fetchone()
    if row is None or instant(row[0])>instant(now.isoformat() if hasattr(now,"isoformat") else now):
        raise ValueError("decision_feedback_observation_clock_regressed")
    if not con.in_transaction:
        raise RuntimeError("decision_feedback_transaction_required")
    con.execute("SAVEPOINT decision_feedback_observed")
    try:
        result=persist(con,material,now)
        saved=con.execute("SELECT created_at FROM cognitive_effect_divergences WHERE cycle_id=? AND step_id=? AND observation_sha256=?",(cycle["cycle_id"],receipt["step_id"],receipt["observation_sha256"])).fetchone()
        if saved is None or instant(saved[0])!=instant(row[0]) or observation_material(con,cycle,receipt)!=material:
            raise ValueError("decision_feedback_source_changed_during_write")
    except BaseException:
        con.execute("ROLLBACK TO decision_feedback_observed")
        con.execute("RELEASE decision_feedback_observed")
        raise
    con.execute("RELEASE decision_feedback_observed")
    return result


def review_inventory(con,cycle):
    """Redacted read-only evidence inventory. Recompute projection counts
    from retained native observations rather than trusting feedback totals.
    """
    rev=verify_cycle_plan_revision(cycle)
    rows=con.execute("""SELECT feedback_sha256,revision_sha256,source_kind,source_sha256,receipt_json,created_at
        FROM cognitive_decision_feedback_receipts WHERE cycle_id=? ORDER BY feedback_sha256 LIMIT 129""",(cycle["cycle_id"],)).fetchall()
    if len(rows)>128:
        return {"status":"inventory_budget_exceeded","native_outcome_verified":False,"policy_changed":False}
    counts={"caller_reports":0,"native_projection_observations":0,"review_adjustment_proposals":0}
    from services.fabric.msc_plan_timing import instant
    for pin,revision,kind,source,raw,created_at in rows:
        instant(created_at)
        r=json.loads(raw)
        if (r.get("feedback_sha256")!=pin or pin!=digest({k:v for k,v in r.items() if k!="feedback_sha256"})
            or revision!=rev["revision_sha256"] or r.get("revision_sha256")!=revision or r.get("scope_sha256")!=rev["scope_sha256"]
            or r.get("cycle_id")!=cycle["cycle_id"] or r.get("source_kind")!=kind or r.get("source_sha256")!=source
            or any(r.get(k) is not False for k in ("native_effect_verified","policy_changed","learning_dispatched","automatic_adjustment_allowed","execution_allowed","grants_authority"))
            or r.get("verified_outcome") is not None or r.get("prediction_error") is not None):
            raise ValueError("decision_feedback_inventory_binding")
        if kind=="native_projection_observation":
            row=con.execute("SELECT receipt_json,created_at FROM cognitive_effect_divergences WHERE cycle_id=? AND step_id=? AND observation_sha256=?",(cycle["cycle_id"],r["step_id"],source)).fetchone()
            if row is None or instant(row[1])>instant(created_at) or observation_material(con,cycle,json.loads(row[0]))!={k:v for k,v in r.items() if k!="feedback_sha256"}:
                raise ValueError("decision_feedback_inventory_observation")
            counts["native_projection_observations"]+=1
        elif kind=="unverified_caller_report":
            score=r["reported_score"]
            if type(score) not in (int,float) or not -1<=score<=1 or not math.isfinite(score):
                raise ValueError("decision_feedback_inventory_score")
            expected={**base(cycle,kind,source),"reported_score":score,"observed_projection_status":None,
                "verified_outcome":None,"prediction_error":None,"adjustment_proposal":proposal("negative_unverified_report_requires_investigation") if score<0 else None}
            if expected!={k:v for k,v in r.items() if k!="feedback_sha256"}:
                raise ValueError("decision_feedback_inventory_report")
            counts["caller_reports"]+=1
        else:
            raise ValueError("decision_feedback_inventory_kind")
        counts["review_adjustment_proposals"]+=int(r["adjustment_proposal"] is not None)
    return {"status":"local_inventory_verified",**counts,"native_outcome_verified":False,"policy_changed":False}
