"""PR37-127: durable candidate checkpoints; unresolved effects forbid retry.

No native execution adapter exists in this lane. A review grant cannot record
an actual completed effect or start dispatch. An isolated reconciliation model
is available for testing the failure boundary without a live side effect.
"""
import json
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_branch_failure_isolation import from_recovery as isolate_failures
from services.fabric.msc_completion_aggregation import from_evidence as aggregate_completion

SCHEMA="MSC-PLAN-CHECKPOINT-1.0"
DDL="""
CREATE TABLE IF NOT EXISTS cognitive_plan_checkpoints(
    cycle_id TEXT NOT NULL REFERENCES cognitive_cycles(cycle_id),
    step_id TEXT NOT NULL, revision_sha256 TEXT NOT NULL,
    receipt_json TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY(cycle_id,step_id));
CREATE TABLE IF NOT EXISTS cognitive_checkpoint_uncertainties(
    cycle_id TEXT NOT NULL, step_id TEXT NOT NULL,
    receipt_json TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY(cycle_id,step_id),
    FOREIGN KEY(cycle_id,step_id) REFERENCES cognitive_plan_checkpoints(cycle_id,step_id));
"""

def seal(material):
    return {**material,"checkpoint_sha256":digest(material)}

def verify(receipt):
    if (type(receipt) is not dict or receipt.get("schema")!=SCHEMA
        or receipt.get("checkpoint_sha256")!=digest({k:v for k,v in receipt.items() if k!="checkpoint_sha256"})
        or receipt.get("execution_allowed") is not False or receipt.get("grants_authority") is not False):
        raise ValueError("plan_checkpoint_receipt_mismatch")
    return receipt

def baseline(cycle):
    rev=verify_cycle_plan_revision(cycle)
    graph=cycle["evidence"]["plan_graph"]
    if not rev["declared"] or rev["scope_admitted"] is not True:
        raise PermissionError("plan_checkpoint_scope_denied")
    steps={r["id"]:r for r in graph["steps"]}
    order=graph["order"]
    if len(steps)!=len(graph["steps"]) or len(steps)!=len(order) or not 1<=len(order)<=32 or set(steps)!=set(order):
        raise ValueError("plan_checkpoint_graph_invalid")
    preceding=set()
    for key in order:
        deps=steps[key]["depends_on"]
        if type(deps) is not list or len(deps)!=len(set(deps)) or not set(deps)<=preceding:
            raise ValueError("plan_checkpoint_dependency_order_invalid")
        preceding.add(key)
    return [seal({"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"step_id":key,
        "revision_sha256":rev["revision_sha256"],"step_sha256":digest(steps[key]),
        "depends_on":steps[key]["depends_on"],"status":"not_dispatched",
        "execution_confirmed":False,"postcondition_verified":False,
        "execution_allowed":False,"grants_authority":False}) for key in order]

def load(con,cycle):
    expected=baseline(cycle)
    rows=con.execute("SELECT step_id,revision_sha256,receipt_json FROM cognitive_plan_checkpoints WHERE cycle_id=? LIMIT 33",
        (cycle["cycle_id"],)).fetchall()
    if not rows:
        if con.execute("SELECT 1 FROM cognitive_checkpoint_uncertainties WHERE cycle_id=? LIMIT 1",(cycle["cycle_id"],)).fetchone():
            raise ValueError("plan_checkpoint_orphan_uncertainty")
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cognitive_effect_divergences'").fetchone() and con.execute("SELECT 1 FROM cognitive_effect_divergences WHERE cycle_id=? LIMIT 1",(cycle["cycle_id"],)).fetchone():
            raise ValueError("plan_checkpoint_orphan_divergence")
        return None
    saved={}
    for key,revision,raw in rows:
        receipt=verify(json.loads(raw))
        if receipt["step_id"]!=key or receipt["revision_sha256"]!=revision:
            raise ValueError("plan_checkpoint_binding_mismatch")
        saved[key]=receipt
    if saved!={r["step_id"]:r for r in expected}:
        raise ValueError("plan_checkpoint_set_mismatch")
    return expected

def initialize(con,cycle,now):
    con.execute("SAVEPOINT checkpoint_initialize")
    try:
        result=_initialize(con,cycle,now)
    except BaseException:
        con.execute("ROLLBACK TO checkpoint_initialize")
        con.execute("RELEASE checkpoint_initialize")
        raise
    con.execute("RELEASE checkpoint_initialize")
    return result

def _initialize(con,cycle,now):
    expected=baseline(cycle)
    stored=load(con,cycle)
    if stored is None:
        con.executemany("INSERT INTO cognitive_plan_checkpoints VALUES(?,?,?,?,?)",
            [(r["cycle_id"],r["step_id"],r["revision_sha256"],json.dumps(r,sort_keys=True),now.isoformat()) for r in expected])
    return recovery(con,cycle)

def uncertainty_receipt(base):
    return seal({"schema":SCHEMA,"cycle_id":base["cycle_id"],"step_id":base["step_id"],
        "revision_sha256":base["revision_sha256"],"baseline_sha256":base["checkpoint_sha256"],
        "status":"uncertain","operator_uncertainty_reported":True,"execution_confirmed":False,
        "postcondition_verified":False,"retry_allowed":False,"execution_allowed":False,"grants_authority":False})

def report_uncertain(con,cycle,step_id,now):
    """Record an operator's uncertainty report, never a claim of actual dispatch."""
    rows=load(con,cycle)
    matches=[r for r in rows or [] if r["step_id"]==step_id]
    if len(matches)!=1:
        raise ValueError("plan_checkpoint_unavailable")
    base=matches[0]
    receipt=uncertainty_receipt(base)
    row=con.execute("SELECT receipt_json FROM cognitive_checkpoint_uncertainties WHERE cycle_id=? AND step_id=?",
        (cycle["cycle_id"],step_id)).fetchone()
    if row:
        if verify(json.loads(row[0]))!=receipt:
            raise ValueError("plan_checkpoint_uncertainty_mismatch")
    else:
        con.execute("INSERT INTO cognitive_checkpoint_uncertainties VALUES(?,?,?,?)",
            (cycle["cycle_id"],step_id,json.dumps(receipt,sort_keys=True),now.isoformat()))
    return receipt

def recovery(con,cycle):
    rows=load(con,cycle)
    if rows is None:
        raise ValueError("plan_checkpoint_unavailable")
    base={r["step_id"]:r for r in rows}
    held={}
    for key,raw in con.execute("SELECT step_id,receipt_json FROM cognitive_checkpoint_uncertainties WHERE cycle_id=? LIMIT 33",(cycle["cycle_id"],)):
        receipt=verify(json.loads(raw))
        if key not in base or key in held or receipt!=uncertainty_receipt(base[key]):
            raise ValueError("plan_checkpoint_uncertainty_mismatch")
        held[key]=receipt
    # A retained native divergence must never lose its uncertainty fence.
    # Older isolated fixtures may not install the divergence table.
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cognitive_effect_divergences'").fetchone():
        reports=con.execute("SELECT step_id,revision_sha256,observation_sha256,receipt_json FROM cognitive_effect_divergences WHERE cycle_id=? LIMIT 129",(cycle["cycle_id"],)).fetchall()
        if len(reports)>128:
            raise ValueError("checkpoint_divergence_inventory_budget")
        for key,revision,pin,raw in reports:
            r=json.loads(raw)
            if (key not in base or revision!=base[key]["revision_sha256"] or r.get("cycle_id")!=cycle["cycle_id"]
                or r.get("step_id")!=key or r.get("revision_sha256")!=revision or r.get("checkpoint_sha256")!=base[key]["checkpoint_sha256"]
                or r.get("observation_sha256")!=pin or pin!=digest({k:v for k,v in r.items() if k!="observation_sha256"})
                or r.get("execution_allowed") is not False or r.get("postcondition_verified") is not False
                or r.get("status") not in ("unknown","diverged","matched_projection_only")):
                raise ValueError("checkpoint_divergence_binding_changed")
            if r["status"]!="matched_projection_only" and key not in held:
                raise ValueError("checkpoint_divergence_uncertainty_missing")
    affected=set(held)
    for row in rows:
        if affected.intersection(row["depends_on"]):
            affected.add(row["step_id"])
    isolation=isolate_failures(cycle,[held[key] for key in sorted(held)])
    completion=aggregate_completion(cycle["evidence"],uncertainties=held) if "completion_aggregation" in cycle["evidence"] else None
    return {"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"revision_sha256":rows[0]["revision_sha256"],
        **({"completion_aggregation":completion} if completion is not None else {}),
        "branch_failure_isolation":isolation,
        "checkpoints":rows,"uncertainties":[held[key] for key in sorted(held)],
        "reconciliation_held_steps":sorted(affected),"verified_completed_steps":[],
        "resume_step":None,"native_reconciliation_adapter_available":False,
        "automatic_retry_allowed":False,"execution_allowed":False,"grants_authority":False}

def reconciliation_model(intent_persisted,independent_result):
    """Pure model for a crash after intent; never a native reconciliation receipt."""
    if type(intent_persisted) is not bool or independent_result not in ("applied","not_applied","unknown"):
        raise ValueError("invalid_checkpoint_model")
    if not intent_persisted:
        state="not_dispatched" if independent_result=="unknown" else "inconsistent"
    elif independent_result=="applied":
        state="model_effect_confirmed"
    elif independent_result=="not_applied":
        state="model_no_effect_confirmed"
    else:
        state="uncertain"
    return {"model_state":state,"native_effect_verified":False,"retry_allowed":False,"execution_allowed":False}
