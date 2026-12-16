"""PR37-137: persistent operation-key deduplication for native review writes.

The receipt and corresponding SQLite mutation must commit together. This
registry is not an external-effect ledger and never authorizes dispatch.
"""
import json
import re
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-DECISION-IDEMPOTENCY-1.0"
KEY=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{15,127}\Z")
ACTIONS=frozenset({"record_plan_review"})
DDL="""CREATE TABLE IF NOT EXISTS cognitive_decision_operations(
    key_sha256 TEXT PRIMARY KEY, action TEXT NOT NULL, scope_sha256 TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL, cycle_id TEXT NOT NULL REFERENCES cognitive_cycles(cycle_id),
    receipt_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_decision_operations_cycle ON cognitive_decision_operations(cycle_id);"""
SELECT="SELECT action,scope_sha256,payload_sha256,cycle_id,receipt_json FROM cognitive_decision_operations WHERE key_sha256=?"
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

def verify(binding,row):
    if tuple(row[:4])!=(binding["action"],binding["scope_sha256"],binding["payload_sha256"],binding["cycle_id"]):
        raise PermissionError("decision_operation_key_conflict")
    receipt=json.loads(row[4])
    if (type(receipt) is not dict or any(receipt.get(k)!=v for k,v in binding.items())
        or receipt.get("operation_sha256")!=digest({k:v for k,v in receipt.items() if k!="operation_sha256"})
        or receipt.get("execution_allowed") is not False or receipt.get("native_effect_verified") is not False
        or receipt.get("grants_authority") is not False or receipt.get("status")!="review_recorded"):
        raise ValueError("decision_operation_receipt_mismatch")
    return receipt

def lookup(con,binding):
    row=con.execute(SELECT,(binding["key_sha256"],)).fetchone()
    return verify(binding,row) if row is not None else None

def record(con,binding,result,now):
    if not con.in_transaction:
        raise RuntimeError("decision_operation_transaction_required")
    receipt={**binding,"status":"review_recorded","result":result,
        "native_effect_verified":False,"execution_allowed":False,"grants_authority":False}
    receipt["operation_sha256"]=digest(receipt)
    if len(canonical(receipt))>MAX_RECEIPT_BYTES:
        raise ValueError("decision_operation_receipt_budget")
    con.execute("INSERT INTO cognitive_decision_operations VALUES(?,?,?,?,?,?,?)",
        (binding["key_sha256"],binding["action"],binding["scope_sha256"],binding["payload_sha256"],
         binding["cycle_id"],json.dumps(receipt,sort_keys=True),now.isoformat()))
    return receipt
