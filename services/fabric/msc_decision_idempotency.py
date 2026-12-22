"""PR37-137: persistent operation-key deduplication for native review writes.

The receipt and corresponding SQLite mutation must commit together. This
registry is not an external-effect ledger and never authorizes dispatch.
"""
import json
import re
from datetime import datetime,timezone
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-DECISION-IDEMPOTENCY-1.0"
KEY=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{15,127}\Z")
ACTIONS=frozenset({"record_plan_review","defer_decision","plan_checkpoint_review"})
DDL="""CREATE TABLE IF NOT EXISTS cognitive_decision_operations(
    key_sha256 TEXT PRIMARY KEY, action TEXT NOT NULL, scope_sha256 TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL, cycle_id TEXT NOT NULL REFERENCES cognitive_cycles(cycle_id),
    receipt_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_decision_operations_cycle ON cognitive_decision_operations(cycle_id);"""
SELECT="SELECT action,scope_sha256,payload_sha256,cycle_id,receipt_json,created_at FROM cognitive_decision_operations WHERE key_sha256=?"
MAX_RECEIPT_BYTES=262144

def bind(operation_key,action,review,parameters):
    if type(operation_key) is not str or not KEY.fullmatch(operation_key):
        raise ValueError("invalid_decision_operation_key")
    if action not in ACTIONS or type(parameters) is not dict:
        raise ValueError("invalid_decision_operation_action")
    if review.get("operator_review_attested") is not True or review.get("execution_approval") is not False:
        raise PermissionError("decision_operation_review_denied")
    # Grant rotation must not silently change the identity of an old request.
    # The grant receipt digest is included in the payload, not in the key.
    binding={"schema":SCHEMA,"key_sha256":digest(operation_key),"action":action,
        "scope_sha256":review["scope_sha256"],"cycle_id":review["cycle_id"],
        "payload_sha256":digest({"action":action,"review_receipt_sha256":review["receipt_sha256"],
            "revision_sha256":review["revision_sha256"],"parameters":parameters})}
    return binding

def clock(value):
    if isinstance(value,str):
        value=datetime.fromisoformat(value)
    if not isinstance(value,datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("decision_operation_clock_invalid")
    return value.astimezone(timezone.utc)

def verify(binding,row):
    if tuple(row[:4])!=(binding["action"],binding["scope_sha256"],binding["payload_sha256"],binding["cycle_id"]):
        raise PermissionError("decision_operation_key_conflict")
    if type(row[4]) is not str or len(row[4].encode('utf-8'))>MAX_RECEIPT_BYTES*6:
        raise ValueError("decision_operation_receipt_budget")
    receipt=json.loads(row[4])
    clock(row[5])
    if (type(receipt) is not dict or set(receipt)!=set(binding)|{"status","result","native_effect_verified","execution_allowed","grants_authority","operation_sha256"}
        or any(receipt.get(k)!=v for k,v in binding.items())
        or receipt.get("operation_sha256")!=digest({k:v for k,v in receipt.items() if k!="operation_sha256"})
        or receipt.get("execution_allowed") is not False or receipt.get("native_effect_verified") is not False
        or receipt.get("grants_authority") is not False or receipt.get("status")!="review_recorded"
        or type(receipt.get("result")) is not dict or len(canonical(receipt))>MAX_RECEIPT_BYTES):
        raise ValueError("decision_operation_receipt_mismatch")
    return receipt

def lookup(con,binding):
    row=con.execute(SELECT,(binding["key_sha256"],)).fetchone()
    if row is None:
        # An independently retained local postcondition forbids recreating
        # a lost operation receipt after a restart.
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cognitive_local_postconditions'").fetchone() and con.execute("SELECT 1 FROM cognitive_local_postconditions WHERE key_sha256=?",(binding["key_sha256"],)).fetchone():
            raise ValueError("decision_operation_orphan_postcondition")
        return None
    return verify(binding,row)

def record(con,binding,result,now):
    if not con.in_transaction:
        raise RuntimeError("decision_operation_transaction_required")
    con.execute("SAVEPOINT decision_operation_record")
    try:
        result=_record(con,binding,result,now)
    except BaseException:
        con.execute("ROLLBACK TO decision_operation_record")
        con.execute("RELEASE decision_operation_record")
        raise
    con.execute("RELEASE decision_operation_record")
    return result

def _record(con,binding,result,now):
    if not con.in_transaction:
        raise RuntimeError("decision_operation_transaction_required")
    clock(now)
    if type(result) is not dict:
        raise ValueError("decision_operation_result_invalid")
    if lookup(con,binding) is not None:
        raise ValueError("decision_operation_already_recorded")
    receipt={**binding,"status":"review_recorded","result":result,
        "native_effect_verified":False,"execution_allowed":False,"grants_authority":False}
    receipt["operation_sha256"]=digest(receipt)
    if len(canonical(receipt))>MAX_RECEIPT_BYTES:
        raise ValueError("decision_operation_receipt_budget")
    con.execute("INSERT INTO cognitive_decision_operations VALUES(?,?,?,?,?,?,?)",
        (binding["key_sha256"],binding["action"],binding["scope_sha256"],binding["payload_sha256"],
         binding["cycle_id"],json.dumps(receipt,sort_keys=True),now.isoformat()))
    saved=con.execute(SELECT,(binding["key_sha256"],)).fetchone()
    if saved is None or clock(saved[5])!=clock(now) or lookup(con,binding)!=receipt:
        raise ValueError("decision_operation_write_postcondition")
    return receipt

def atomic_local(con,binding,apply,reconcile,now,*,finalize=None):
    """Internal same-database operation. Caller owns BEGIN IMMEDIATE.

    Never use for external effects or callbacks that commit/open other stores.
    A missing receipt means no committed write from this operation, provided
    the caller obeys the same-database transaction contract.
    """
    if not con.in_transaction:
        raise RuntimeError("decision_operation_transaction_required")
    current=clock(now)
    # Roll back native local writes if receipt creation or reconciliation fails,
    # even when a caller catches the error before the outer transaction exits.
    con.execute("SAVEPOINT decision_local_operation")
    try:
        saved=lookup(con,binding)
        if saved is not None:
            row=con.execute(SELECT,(binding["key_sha256"],)).fetchone()
            if current<clock(row[5]):
                raise ValueError("decision_operation_replay_clock_regressed")
            reconcile(saved["result"])
            receipt=saved
        else:
            result=apply()
            reconcile(result)
            receipt=record(con,binding,result,now)
        # Native postcondition and final grant checks belong to the same
        # savepoint, including when replay adopts a legacy postcondition.
        row_before=con.execute(SELECT,(binding["key_sha256"],)).fetchone()
        if finalize is not None:
            finalize(receipt)
            reconcile(receipt["result"])
        if con.execute(SELECT,(binding["key_sha256"],)).fetchone()!=row_before:
            raise ValueError("decision_operation_metadata_changed")
        if lookup(con,binding)!=receipt:
            raise ValueError("decision_operation_write_postcondition")
    except BaseException:
        con.execute("ROLLBACK TO decision_local_operation")
        con.execute("RELEASE decision_local_operation")
        raise
    con.execute("RELEASE decision_local_operation")
    return receipt

def reconcile_deferred(con,cycle_id,result):
    row=con.execute("SELECT receipt_json,status FROM cognitive_deferred_decisions WHERE cycle_id=?",(cycle_id,)).fetchone()
    if row is None or row[1] not in ("waiting","expired","review_requested","superseded"):
        raise ValueError("decision_operation_native_receipt_missing")
    receipt=json.loads(row[0])
    if (receipt!=result.get("receipt") or receipt.get("cycle_id")!=cycle_id
        or receipt.get("receipt_sha256")!=digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})):
        raise ValueError("decision_operation_native_receipt_mismatch")
    rows=con.execute("SELECT dependency_sha256,projection_sha256 FROM cognitive_deferred_dependencies WHERE cycle_id=? LIMIT 33",(cycle_id,)).fetchall()
    deps=dict(rows)
    if (len(rows)>32 or len(rows)!=len(deps) or type(receipt["dependency_count"]) is not int
        or len(deps)!=receipt["dependency_count"] or digest(deps)!=receipt["dependency_index_sha256"]):
        raise ValueError("decision_operation_native_dependency_mismatch")
    # A historical enqueue receipt is not a current queue-status assertion.

def reconcile_checkpoints(con,cycle,result,uncertain_step_id=None):
    from services.fabric.msc_plan_checkpoints import recovery
    current=recovery(con,cycle)
    if (current["cycle_id"]!=result.get("cycle_id") or current["revision_sha256"]!=result.get("revision_sha256")
        or current["checkpoints"]!=result.get("checkpoints")):
        raise ValueError("decision_operation_checkpoint_mismatch")
    prior={r["step_id"]:r for r in result["uncertainties"]}
    actual={r["step_id"]:r for r in current["uncertainties"]}
    if (len(prior)!=len(result["uncertainties"]) or len(actual)!=len(current["uncertainties"])
        or result.get("execution_allowed") is not False or result.get("grants_authority") is not False
        or result.get("automatic_retry_allowed") is not False or result.get("verified_completed_steps")!=[]):
        raise ValueError("decision_operation_checkpoint_state_invalid")
    if any(actual.get(k)!=v for k,v in prior.items()) or (uncertain_step_id is not None and uncertain_step_id not in prior):
        raise ValueError("decision_operation_uncertainty_missing")
    from services.fabric.msc_selective_replanning import downstream
    if result.get("reconciliation_held_steps")!=sorted(downstream(cycle["evidence"]["plan_graph"],prior)):
        raise ValueError("decision_operation_checkpoint_hold_mismatch")
    # Later uncertainty reports remain authoritative; replay never erases them.
