"""PR37-141: durable candidate cancellation; never claims external reversal."""
import json
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_plan_checkpoints import load,recovery
from services.fabric import msc_resource_reservations as reservations

SCHEMA="MSC-PLAN-CANCELLATION-1.0"
REASONS=frozenset({"operator_cancelled","unsafe_to_continue","objective_withdrawn"})
DDL="""CREATE TABLE IF NOT EXISTS cognitive_plan_cancellations(
    cycle_id TEXT PRIMARY KEY REFERENCES cognitive_cycles(cycle_id),
    revision_sha256 TEXT NOT NULL,receipt_json TEXT NOT NULL,created_at TEXT NOT NULL);"""

def get(con,cycle_id):
    row=con.execute("SELECT revision_sha256,receipt_json FROM cognitive_plan_cancellations WHERE cycle_id=?",(cycle_id,)).fetchone()
    if row is None:
        return None
    r=json.loads(row[1])
    if (type(r) is not dict or r.get("schema")!=SCHEMA or r.get("cycle_id")!=cycle_id
        or r.get("revision_sha256")!=row[0] or r.get("cancellation_sha256")!=digest({k:v for k,v in r.items() if k!="cancellation_sha256"})
        or r.get("execution_allowed") is not False or r.get("external_effects_reversed") is not False
        or r.get("future_candidate_work_blocked") is not True
        or r.get("reason") not in REASONS or r.get("grants_authority") is not False
        or r.get("external_worker_stopped_verified") is not False or r.get("external_effect_inventory_complete") is not False
        or r.get("automatic_retry_allowed") is not False or r.get("native_reconciliation_required") is not True):
        raise ValueError("plan_cancellation_receipt_mismatch")
    for key,cap in (("reported_uncertain_steps",32),("invalidated_deferred_cycle_ids",128)):
        ids=r.get(key)
        if type(ids) is not list or len(ids)>cap or any(type(x) is not str or not x for x in ids) or ids!=sorted(set(ids)):
            raise ValueError("plan_cancellation_inventory_invalid")
    return r

def require_active(con,cycle_id):
    if get(con,cycle_id) is not None:
        raise PermissionError("plan_cancelled")

def cancel(con,cycle,review,reason,now):
    if not con.in_transaction:
        raise RuntimeError("plan_cancellation_transaction_required")
    con.execute("SAVEPOINT plan_cancel_local")
    try:
        receipt=_cancel(con,cycle,review,reason,now)
    except BaseException:
        con.execute("ROLLBACK TO plan_cancel_local")
        con.execute("RELEASE plan_cancel_local")
        raise
    con.execute("RELEASE plan_cancel_local")
    return receipt

def _cancel(con,cycle,review,reason,now):
    if type(reason) is not str or reason not in REASONS:
        raise ValueError("invalid_plan_cancellation_reason")
    rev=verify_cycle_plan_revision(cycle)
    if (not rev["declared"] or rev["scope_admitted"] is not True
        or review["cycle_id"]!=cycle["cycle_id"] or review["revision_sha256"]!=rev["revision_sha256"]
        or review["operator_review_attested"] is not True or review["execution_approval"] is not False):
        raise PermissionError("plan_cancellation_binding_denied")
    prior=get(con,cycle["cycle_id"])
    if prior is not None:
        if (prior["revision_sha256"]!=rev["revision_sha256"] or prior["reason"]!=reason
            or prior["review_receipt_sha256"]!=review["receipt_sha256"]):
            raise PermissionError("plan_cancellation_already_recorded")
        return prior
    state=recovery(con,cycle) if load(con,cycle) is not None else None
    uncertain=[] if state is None else sorted(r["step_id"] for r in state["uncertainties"])
    rows=con.execute("""SELECT cycle_id FROM cognitive_deferred_decisions
        WHERE status IN ('waiting','review_requested') AND
        (cycle_id=? OR (CASE WHEN json_valid(wake_json) THEN json_extract(wake_json,'$.new_cycle_id') END)=?)
        ORDER BY cycle_id LIMIT 129""",(cycle["cycle_id"],cycle["cycle_id"])).fetchall()
    if len(rows)>128:
        raise ValueError("plan_cancellation_dependency_budget")
    invalidated=[r[0] for r in rows]
    for cid in invalidated:
        if con.execute("UPDATE cognitive_deferred_decisions SET status='superseded' WHERE cycle_id=? AND status IN ('waiting','review_requested')",(cid,)).rowcount!=1:
            raise ValueError("plan_cancellation_deferred_update_conflict")
    release=reservations.release(con,cycle["cycle_id"],"cancelled",now)
    receipt={"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],
        "scope_sha256":rev["scope_sha256"],"review_receipt_sha256":review["receipt_sha256"],"reason":reason,
        "checkpoint_state_sha256":digest(state) if state is not None else None,
        "reported_uncertain_steps":uncertain,"invalidated_deferred_cycle_ids":invalidated,
        "logical_reservation_release_sha256":release["release_sha256"] if release is not None else None,
        "future_candidate_work_blocked":True,"external_effect_inventory_complete":False,
        "external_effects_reversed":False,"external_worker_stopped_verified":False,
        "native_reconciliation_required":True,"automatic_retry_allowed":False,
        "execution_allowed":False,"grants_authority":False}
    receipt["cancellation_sha256"]=digest(receipt)
    con.execute("INSERT INTO cognitive_plan_cancellations VALUES(?,?,?,?)",
        (cycle["cycle_id"],rev["revision_sha256"],json.dumps(receipt,sort_keys=True),now.isoformat()))
    return receipt
