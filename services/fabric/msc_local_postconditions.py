"""PR37-139: per-action durable local postconditions, not external effect proof."""
import json
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_decision_idempotency import lookup,reconcile_deferred,reconcile_checkpoints,SELECT as OP_SELECT,clock
from services.fabric.msc_plan_approval import store_or_check
from services.fabric.msc_plan_revision import verify_cycle_plan_revision

SCHEMA="MSC-LOCAL-POSTCONDITION-1.0"
DDL="""CREATE TABLE IF NOT EXISTS cognitive_local_postconditions(
    key_sha256 TEXT PRIMARY KEY REFERENCES cognitive_decision_operations(key_sha256),
    operation_sha256 TEXT NOT NULL, receipt_json TEXT NOT NULL, created_at TEXT NOT NULL);"""

def check(con,binding,cycle,review,now,*,allow_adoption=True):
    """Check actual backing rows, not caller-supplied HTTP status or success flags."""
    if not con.in_transaction:
        raise RuntimeError("local_postcondition_transaction_required")
    rev=verify_cycle_plan_revision(cycle)
    if (binding["cycle_id"]!=cycle["cycle_id"] or binding["scope_sha256"]!=rev["scope_sha256"]
        or review["cycle_id"]!=cycle["cycle_id"] or review["revision_sha256"]!=rev["revision_sha256"]
        or review.get("scope_sha256")!=rev["scope_sha256"]
        or review.get("operator_review_attested") is not True or review.get("execution_approval") is not False):
        raise PermissionError("local_postcondition_binding_denied")
    if store_or_check(con,review,record=False,now=now)!=review:
        raise PermissionError("local_postcondition_review_changed")
    op=lookup(con,binding)
    if op is None:
        return {"schema":SCHEMA,"status":"missing_operation_receipt","local_postcondition_verified":False,
                "external_effect_verified":False,"plan_step_completed":False,"execution_allowed":False}
    operation_row=con.execute(OP_SELECT,(binding["key_sha256"],)).fetchone()
    if operation_row is None or clock(operation_row[5])>clock(now):
        raise ValueError("local_postcondition_operation_clock_invalid")
    action=binding["action"]
    result=op["result"]
    # Reconstruct the bounded action parameter domain and pin the exact grant.
    if action=="plan_checkpoint_review" and (type(result.get("uncertainties")) is not list or len(result["uncertainties"])>32):
        raise ValueError("local_postcondition_uncertainty_budget")
    parameters=[{}] if action!="plan_checkpoint_review" else [
        {"uncertain_step_id":key} for key in [None,*[r["step_id"] for r in result["uncertainties"]]]]
    matches=[p for p in parameters if binding["payload_sha256"]==digest({"action":action,
        "review_receipt_sha256":review["receipt_sha256"],"revision_sha256":rev["revision_sha256"],
        "parameters":p})]
    if len(parameters)>33 or len(matches)!=1:
        raise PermissionError("local_postcondition_operation_grant_mismatch")
    if action=="record_plan_review":
        if result!=review:
            raise ValueError("local_postcondition_review_mismatch")
        kind="review_attestation_present"
    elif action=="defer_decision":
        reconcile_deferred(con,cycle["cycle_id"],result)
        kind="deferred_receipt_and_dependencies_present"
    elif action=="plan_checkpoint_review":
        reconcile_checkpoints(con,cycle,result,uncertain_step_id=matches[0]["uncertain_step_id"])
        kind="checkpoint_and_uncertainty_history_present"
    else:
        raise ValueError("local_postcondition_action_unsupported")
    receipt={"schema":SCHEMA,"key_sha256":binding["key_sha256"],"operation_sha256":op["operation_sha256"],
        "cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],"action":action,
        "status":"verified_local_record","postcondition_kind":kind,"result_sha256":digest(result),
        "local_postcondition_verified":True,"external_effect_verified":False,
        "plan_step_completed":False,"transport_status_used_as_proof":False,
        "execution_allowed":False,"grants_authority":False}
    receipt["postcondition_sha256"]=digest(receipt)
    old=con.execute("SELECT operation_sha256,receipt_json,created_at FROM cognitive_local_postconditions WHERE key_sha256=?",
                    (binding["key_sha256"],)).fetchone()
    if old:
        if (old[0]!=op["operation_sha256"] or json.loads(old[1])!=receipt
            or not clock(operation_row[5])<=clock(old[2])<=clock(now)):
            raise ValueError("local_postcondition_receipt_mismatch")
    else:
        if not allow_adoption:
            raise ValueError("local_postcondition_receipt_missing")
        con.execute("SAVEPOINT local_postcondition_write")
        try:
            con.execute("INSERT INTO cognitive_local_postconditions VALUES(?,?,?,?)",
                        (binding["key_sha256"],op["operation_sha256"],json.dumps(receipt,sort_keys=True),now.isoformat()))
            saved=con.execute("SELECT operation_sha256,receipt_json,created_at FROM cognitive_local_postconditions WHERE key_sha256=?",(binding["key_sha256"],)).fetchone()
            if saved is None or saved[0]!=op["operation_sha256"] or json.loads(saved[1])!=receipt or clock(saved[2])!=clock(now):
                raise ValueError("local_postcondition_write_mismatch")
            if con.execute(OP_SELECT,(binding["key_sha256"],)).fetchone()!=operation_row or lookup(con,binding)!=op:
                raise ValueError("local_postcondition_operation_changed")
            if check(con,binding,cycle,review,now,allow_adoption=False)!=receipt:
                raise ValueError("local_postcondition_native_backing_changed")
        except BaseException:
            con.execute("ROLLBACK TO local_postcondition_write")
            con.execute("RELEASE local_postcondition_write")
            raise
        con.execute("RELEASE local_postcondition_write")
    return receipt

def transport_status(http_status):
    if type(http_status) is not int or not 100<=http_status<=599:
        raise ValueError("invalid_transport_status")
    return {"schema":SCHEMA,"transport_acknowledged":200<=http_status<300,
            "status":"unverified_transport","local_postcondition_verified":False,
            "external_effect_verified":False,"plan_step_completed":False,
            "execution_allowed":False,"retry_allowed":False}

def no_op(expected,observed,*,native_effect_receipt_available=False):
    """Typed model-only no-op observation; never substitutes for a native receipt."""
    if type(native_effect_receipt_available) is not bool or native_effect_receipt_available:
        raise ValueError("native_no_op_adapter_unavailable")
    return {"schema":SCHEMA,"status":"matching_projection_only" if expected is not None and expected==observed else "unverified_no_op",
            "native_no_op_verified":False,"plan_step_completed":False,"execution_allowed":False}


def require_verified(con,binding,cycle,review,now):
    receipt=check(con,binding,cycle,review,now)
    if check(con,binding,cycle,review,now,allow_adoption=False)!=receipt:
        raise ValueError("local_postcondition_readback_changed")
    if receipt.get("local_postcondition_verified") is not True:
        raise ValueError("local_postcondition_unverified")
    return receipt
