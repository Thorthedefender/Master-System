"""PR37-129: revision-bound compensation review registry.

Native candidate checkpoints do not prove a completed effect. Never accept
an effect ID, a model result or an operator review as execution evidence.
"""
import json
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_plan_rollback import verify_cycle_rollback
from services.fabric.msc_plan_checkpoints import recovery
from services.system.msc_master_capabilities import REGISTRY

SCHEMA="MSC-COMPENSATION-REGISTRY-1.0"
DDL="""CREATE TABLE IF NOT EXISTS cognitive_compensation_reviews(
    cycle_id TEXT NOT NULL, step_id TEXT NOT NULL, revision_sha256 TEXT NOT NULL,
    receipt_json TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY(cycle_id,step_id),
    FOREIGN KEY(cycle_id,step_id) REFERENCES cognitive_plan_checkpoints(cycle_id,step_id));"""

def expected(cycle,step_id,review,checkpoint_state):
    rev=verify_cycle_plan_revision(cycle)
    if (not rev["declared"] or rev["scope_admitted"] is not True
        or review["cycle_id"]!=cycle["cycle_id"] or review["revision_sha256"]!=rev["revision_sha256"]
        or review["operator_review_attested"] is not True or review["execution_approval"] is not False):
        raise PermissionError("compensation_review_binding_denied")
    if (checkpoint_state.get("cycle_id")!=cycle["cycle_id"] or checkpoint_state.get("revision_sha256")!=rev["revision_sha256"]
        or checkpoint_state.get("execution_allowed") is not False or checkpoint_state.get("grants_authority") is not False):
        raise ValueError("compensation_checkpoint_state_binding_mismatch")
    rows=[r for r in verify_cycle_rollback(cycle)["steps"] if r["step_id"]==step_id]
    bases=[r for r in checkpoint_state["checkpoints"] if r["step_id"]==step_id]
    if len(rows)!=1 or len(bases)!=1:
        raise ValueError("compensation_step_unavailable")
    row,base=rows[0],bases[0]
    if (base.get("cycle_id")!=cycle["cycle_id"] or base.get("revision_sha256")!=rev["revision_sha256"]
        or base.get("status")!="not_dispatched" or base.get("execution_confirmed") is not False
        or base.get("postcondition_verified") is not False):
        raise ValueError("compensation_checkpoint_baseline_binding_mismatch")
    cap=REGISTRY.by_id.get(row["compensation_capability_id"])
    matched=(cap is not None and cap.lifecycle=="active" and cap.method=="POST"
             and cap.revision==row["compensation_revision"] and row["compensation_catalog_matched"] is True)
    blockers={"native_completed_effect_unverified","native_compensation_grant_missing",
              "native_compensation_adapter_missing","current_target_version_unverified"}
    if not matched:
        blockers.add("compensation_catalog_binding_unverified")
    if row["status"]=="reported_irreversible":
        blockers.add("irreversible_effect")
    if row["status"]!="isolated_model_only":
        blockers.add("compensation_model_or_scope_held")
    if step_id in checkpoint_state["reconciliation_held_steps"]:
        blockers.add("checkpoint_reconciliation_required")
    receipt={"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"step_id":step_id,
        "revision_sha256":rev["revision_sha256"],"scope_sha256":rev["scope_sha256"],
        "step_sha256":base["step_sha256"],"checkpoint_sha256":base["checkpoint_sha256"],
        "rollback_step_sha256":digest(row),"review_receipt_sha256":review["receipt_sha256"],
        "compensation_capability_id":row["compensation_capability_id"],
        "compensation_revision":row["compensation_revision"],"catalog_matched":matched,
        "completed_effect_id":None,"completed_effect_verified":False,
        "compensation_grant_verified":False,"compensation_dispatched":False,
        "execution_allowed":False,"grants_authority":False}
    return {**receipt,"registry_sha256":digest(receipt)},sorted(blockers)

def register(con,cycle,step_id,review,now):
    receipt,blockers=expected(cycle,step_id,review,recovery(con,cycle))
    row=con.execute("SELECT revision_sha256,receipt_json FROM cognitive_compensation_reviews WHERE cycle_id=? AND step_id=?",
                    (cycle["cycle_id"],step_id)).fetchone()
    if row:
        if row[0]!=receipt["revision_sha256"] or json.loads(row[1])!=receipt:
            raise PermissionError("compensation_registry_binding_changed")
    else:
        con.execute("INSERT INTO cognitive_compensation_reviews VALUES(?,?,?,?,?)",
                    (cycle["cycle_id"],step_id,receipt["revision_sha256"],json.dumps(receipt,sort_keys=True),now.isoformat()))
    saved=con.execute("SELECT revision_sha256,receipt_json FROM cognitive_compensation_reviews WHERE cycle_id=? AND step_id=?",(cycle["cycle_id"],step_id)).fetchone()
    if saved is None or saved[0]!=receipt["revision_sha256"] or json.loads(saved[1])!=receipt:
        raise ValueError("compensation_registry_postcondition")
    return {"receipt":receipt,"blockers":blockers,"created":row is None,"disposition":"held",
            "execution_allowed":False,"retry_allowed":False}

def native_rehearsal_review(cycle,step_id,review,registration,impact):
    """Bind an actual isolated rollback rehearsal to the registered step.
    A transaction rollback is not compensation of a committed effect.
    """
    rev=verify_cycle_plan_revision(cycle)
    if (impact.get("live_impact_sha256")!=digest({k:v for k,v in impact.items() if k!="live_impact_sha256"})
        or impact.get("cycle_id")!=cycle["cycle_id"] or impact.get("revision_sha256")!=rev["revision_sha256"]
        or impact.get("review_receipt_sha256")!=review["receipt_sha256"]
        or impact.get("execution_allowed") is not False or impact.get("mutation_performed") is not False):
        raise ValueError("compensation_native_impact_binding")
    rows=[r for r in impact["steps"] if r["step_id"]==step_id]
    if len(rows)!=1:
        raise ValueError("compensation_native_step_missing")
    row=rows[0]
    rehearsal=row.get("isolated_transaction_rollback")
    if rehearsal is not None:
        if (row["native_footprint_available"] is not True
            or rehearsal.get("rehearsal_sha256")!=digest({k:v for k,v in rehearsal.items() if k!="rehearsal_sha256"})
            or rehearsal.get("footprint_sha256")!=digest(row["native_footprint"])
            or rehearsal.get("live_mutation_performed") is not False
            or rehearsal.get("committed_effect_compensation_verified") is not False):
            raise ValueError("compensation_native_rehearsal_binding")
    material={"schema":"MSC-COMPENSATION-NATIVE-REHEARSAL-1.0",
        "registry_sha256":registration["receipt"]["registry_sha256"],"impact_sha256":impact["live_impact_sha256"],
        "step_id":step_id,"rehearsal_sha256":rehearsal["rehearsal_sha256"] if rehearsal else None,
        "isolated_native_rollback_passed":bool(rehearsal and rehearsal["isolated_transaction_rollback_passed"] is True),
        "committed_effect_compensation_verified":False,"execution_allowed":False,"grants_authority":False}
    return {**material,"review_sha256":digest(material)}

def isolated_effect_match(effect,request,current_revision):
    """Pure synthetic exact-effect model; no receipt can authorize native rollback."""
    fields=("operation_id","effect_id","scope_sha256","target_sha256","effect_revision","compensation_revision")
    if (type(effect) is not dict or type(request) is not dict or set(effect)!=set(fields) or set(request)!=set(fields)
        or any(type(effect[k]) is not str or not effect[k] for k in fields[:-2])
        or any(type(effect[k]) is not int or effect[k]<1 for k in fields[-2:])
        or any(type(request[k]) is not type(effect[k]) for k in fields)
        or type(current_revision) is not int or current_revision<1
        or any(type(request[k]) is not int or request[k]<1 for k in fields[-2:])
        or any(not request[k] for k in fields[:-2])):
        raise ValueError("invalid_compensation_model_binding")
    matched=all(effect[k]==request[k] for k in fields) and current_revision==effect["effect_revision"]
    return {"isolated_binding_matched":matched,"native_effect_verified":False,
            "compensation_dispatched":False,"execution_allowed":False}
