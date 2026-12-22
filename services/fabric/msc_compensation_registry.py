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

EVIDENCE_DDL="""CREATE TABLE IF NOT EXISTS cognitive_compensation_rehearsals(
    cycle_id TEXT NOT NULL,step_id TEXT NOT NULL,registry_sha256 TEXT NOT NULL,
    rehearsal_sha256 TEXT NOT NULL,receipt_json TEXT NOT NULL,created_at TEXT NOT NULL,
    PRIMARY KEY(cycle_id,step_id,rehearsal_sha256),
    FOREIGN KEY(cycle_id,step_id) REFERENCES cognitive_compensation_reviews(cycle_id,step_id));"""
MAX_REHEARSALS=32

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
    con.execute("SAVEPOINT compensation_registry_register")
    try:
        result=_register(con,cycle,step_id,review,now)
    except BaseException:
        con.execute("ROLLBACK TO compensation_registry_register")
        con.execute("RELEASE compensation_registry_register")
        raise
    con.execute("RELEASE compensation_registry_register")
    return result

def _register(con,cycle,step_id,review,now):
    from services.fabric.msc_plan_timing import instant
    checkpoint_state=recovery(con,cycle)
    receipt,blockers=expected(cycle,step_id,review,checkpoint_state)
    row=con.execute("SELECT revision_sha256,receipt_json,created_at FROM cognitive_compensation_reviews WHERE cycle_id=? AND step_id=?",
                    (cycle["cycle_id"],step_id)).fetchone()
    if row:
        if row[0]!=receipt["revision_sha256"] or json.loads(row[1])!=receipt or instant(row[2])>instant(now.isoformat()):
            raise PermissionError("compensation_registry_binding_changed")
    else:
        con.execute("INSERT INTO cognitive_compensation_reviews VALUES(?,?,?,?,?)",
                    (cycle["cycle_id"],step_id,receipt["revision_sha256"],json.dumps(receipt,sort_keys=True),now.isoformat()))
    saved=con.execute("SELECT revision_sha256,receipt_json,created_at FROM cognitive_compensation_reviews WHERE cycle_id=? AND step_id=?",(cycle["cycle_id"],step_id)).fetchone()
    if saved is None or saved[0]!=receipt["revision_sha256"] or json.loads(saved[1])!=receipt:
        raise ValueError("compensation_registry_postcondition")
    if instant(saved[2])!=instant(row[2] if row else now.isoformat()) or recovery(con,cycle)!=checkpoint_state:
        raise ValueError("compensation_registry_checkpoint_changed")
    return {"receipt":receipt,"blockers":blockers,"created":row is None,"disposition":"held",
            "execution_allowed":False,"retry_allowed":False}

def native_rehearsal_review(cycle,step_id,review,registration,impact):
    """Bind an actual isolated rollback rehearsal to the registered step.
    A transaction rollback is not compensation of a committed effect.
    """
    rev=verify_cycle_plan_revision(cycle)
    reg=registration["receipt"]
    if (reg.get("registry_sha256")!=digest({k:v for k,v in reg.items() if k!="registry_sha256"})
        or reg.get("cycle_id")!=cycle["cycle_id"] or reg.get("step_id")!=step_id
        or reg.get("revision_sha256")!=rev["revision_sha256"] or reg.get("scope_sha256")!=rev["scope_sha256"]
        or reg.get("review_receipt_sha256")!=review["receipt_sha256"] or reg.get("completed_effect_verified") is not False
        or reg.get("execution_allowed") is not False or reg.get("grants_authority") is not False):
        raise ValueError("compensation_native_registry_binding")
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
    committed=row.get("isolated_committed_compensation")
    if committed is not None:
        flags=("isolated_forward_commit_verified","isolated_target_restored","isolated_original_event_preserved","isolated_subscription_history_preserved",
               "stale_revision_rejected","unrelated_effect_rejected","replay_rejected")
        if (row["native_footprint_available"] is not True or committed.get("schema")!="MSC-ISOLATED-COMMITTED-COMPENSATION-1.0"
            or committed.get("rehearsal_sha256")!=digest({k:v for k,v in committed.items() if k!="rehearsal_sha256"})
            or committed.get("footprint_sha256")!=digest(row["native_footprint"])
            or committed.get("target_identity_sha256")!=row["native_footprint"]["target_identity_sha256"]
            or type(committed.get("forward_revision")) is not int or type(committed.get("compensation_revision")) is not int
            or committed["forward_revision"]!=impact["world_revision"]+row["native_footprint"]["expected_revision_increment"]
            or committed["compensation_revision"]!=committed["forward_revision"]+2
            or any(type(committed.get(k)) is not bool for k in flags)
            or committed.get("isolated_committed_compensation_passed") is not all(committed[k] for k in flags)
            or any(committed.get(k) is not False for k in ("live_committed_effect_compensation_verified","external_effects_reversed",
                "live_mutation_performed","execution_allowed","grants_authority"))):
            raise ValueError("compensation_committed_rehearsal_binding")
    material={"schema":"MSC-COMPENSATION-NATIVE-REHEARSAL-1.0",
        "registry_sha256":registration["receipt"]["registry_sha256"],"impact_sha256":impact["live_impact_sha256"],
        "step_id":step_id,"rehearsal_sha256":rehearsal["rehearsal_sha256"] if rehearsal else None,
        "isolated_native_rollback_passed":bool(rehearsal and rehearsal["isolated_transaction_rollback_passed"] is True),
        "isolated_committed_rehearsal_sha256":committed["rehearsal_sha256"] if committed else None,
        "isolated_committed_compensation_passed":bool(committed and committed["isolated_committed_compensation_passed"]),
        "committed_effect_compensation_verified":False,"execution_allowed":False,"grants_authority":False}
    return {**material,"review_sha256":digest(material)}

def retain_committed_rehearsal(con,cycle,step_id,review,registration,impact,now):
    """Persist the first verified isolated committed rehearsal per exact digest.

    A repeated inspection must still obtain current native evidence. This
    history never substitutes for current grants or actual committed effects.
    """
    if not con.in_transaction:
        raise RuntimeError("compensation_rehearsal_transaction_required")
    projection=native_rehearsal_review(cycle,step_id,review,registration,impact)
    if projection["isolated_committed_compensation_passed"] is not True:
        return None
    reg=registration["receipt"]
    committed=next(r["isolated_committed_compensation"] for r in impact["steps"] if r["step_id"]==step_id)
    material={"schema":"MSC-COMPENSATION-REHEARSAL-HISTORY-1.0","cycle_id":cycle["cycle_id"],"step_id":step_id,
        "registry_sha256":reg["registry_sha256"],"review_receipt_sha256":review["receipt_sha256"],
        "revision_sha256":reg["revision_sha256"],"rehearsal":committed,
        "live_effect_verified":False,"execution_allowed":False,"grants_authority":False}
    receipt={**material,"history_sha256":digest(material)}
    key=(cycle["cycle_id"],step_id,committed["rehearsal_sha256"])
    con.execute("SAVEPOINT compensation_rehearsal_history")
    try:
        registered=con.execute("SELECT receipt_json,created_at FROM cognitive_compensation_reviews WHERE cycle_id=? AND step_id=?",key[:2]).fetchone()
        if registered is None or json.loads(registered[0])!=reg:
            raise ValueError("compensation_rehearsal_registry_missing")
        # Validate all retained bounded history, not just today's matching key.
        history=con.execute("SELECT registry_sha256,rehearsal_sha256,receipt_json,created_at FROM cognitive_compensation_rehearsals WHERE cycle_id=? AND step_id=? LIMIT ?",(*key[:2],MAX_REHEARSALS+1)).fetchall()
        if len(history)>MAX_REHEARSALS:
            raise ValueError("compensation_rehearsal_history_budget")
        from services.fabric.msc_plan_timing import instant
        at=instant(now.isoformat())
        if instant(registered[1])>at:
            raise ValueError("compensation_rehearsal_before_registration")
        for registry_pin,rehearsal_pin,raw,created_at in history:
            if not instant(registered[1])<=instant(created_at)<=at:
                raise PermissionError("compensation_rehearsal_clock_regressed")
            h=json.loads(raw)
            if (registry_pin!=reg["registry_sha256"] or h.get("registry_sha256")!=registry_pin
                or h.get("cycle_id")!=key[0] or h.get("step_id")!=key[1]
                or h.get("review_receipt_sha256")!=review["receipt_sha256"] or h.get("revision_sha256")!=reg["revision_sha256"]
                or h.get("history_sha256")!=digest({k:v for k,v in h.items() if k!="history_sha256"})
                or h.get("rehearsal",{}).get("rehearsal_sha256")!=rehearsal_pin
                or rehearsal_pin!=digest({k:v for k,v in h["rehearsal"].items() if k!="rehearsal_sha256"})
                or any(h.get(k) is not False for k in ("live_effect_verified","execution_allowed","grants_authority"))):
                raise ValueError("compensation_rehearsal_history_changed")
        query="SELECT registry_sha256,receipt_json,created_at FROM cognitive_compensation_rehearsals WHERE cycle_id=? AND step_id=? AND rehearsal_sha256=?"
        prior=con.execute(query,key).fetchone()
        if prior is None:
            if con.execute("SELECT COUNT(*) FROM cognitive_compensation_rehearsals WHERE cycle_id=? AND step_id=?",key[:2]).fetchone()[0]>=MAX_REHEARSALS:
                raise ValueError("compensation_rehearsal_history_budget")
            con.execute("INSERT INTO cognitive_compensation_rehearsals VALUES(?,?,?,?,?,?)",
                (*key[:2],reg["registry_sha256"],key[2],json.dumps(receipt,sort_keys=True),now.isoformat()))
        saved=con.execute(query,key).fetchone()
        if saved is None or saved[0]!=reg["registry_sha256"] or json.loads(saved[1])!=receipt or instant(saved[2])!=(at if prior is None else instant(prior[2])) or con.execute("SELECT receipt_json,created_at FROM cognitive_compensation_reviews WHERE cycle_id=? AND step_id=?",key[:2]).fetchone()!=registered:
            raise ValueError("compensation_rehearsal_history_changed")
    except BaseException:
        con.execute("ROLLBACK TO compensation_rehearsal_history")
        con.execute("RELEASE compensation_rehearsal_history")
        raise
    con.execute("RELEASE compensation_rehearsal_history")
    return {"receipt":receipt,"created":prior is None}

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
