"""PR37-114: typed decision status and non-authorizing outcome receipts.

This module is a pure classification layer, not a dispatch or approval adapter.
Transport acceptance is never proof of effects, and missing verification is
never treated as success. The native candidate lane cannot issue execution
or postcondition evidence.
"""
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-DECISION-OUTCOME-1.0"
STATES=frozenset({"proposed","denied","authorized","deferred","executed","uncertain","verified"})
# Each transition names the required evidence kind, not a grant of authority.
TRANSITIONS={
    ("proposed","denied"):"policy_denial",
    ("proposed","deferred"):"unresolved_prerequisites",
    ("proposed","authorized"):"native_operation_grant",
    ("deferred","denied"):"policy_denial",
    ("deferred","authorized"):"native_operation_grant",
    ("authorized","denied"):"revocation_before_dispatch",
    ("authorized","deferred"):"dispatch_hold",
    ("authorized","executed"):"native_execution_receipt",
    ("authorized","uncertain"):"ambiguous_dispatch_receipt",
    ("executed","uncertain"):"postcondition_unverified",
    ("executed","verified"):"independent_postcondition_receipt",
    ("uncertain","verified"):"independent_postcondition_receipt",
}
NATIVE_REVIEW_STATES={"blocked":"deferred","evidence_needed":"deferred","review_ready":"proposed"}

def transition_requirement(previous,requested):
    if type(previous) is not str or type(requested) is not str or previous not in STATES or requested not in STATES:
        raise ValueError("invalid_decision_outcome_state")
    kind=TRANSITIONS.get((previous,requested))
    if kind is None:
        raise ValueError("decision_outcome_transition_denied")
    return {"schema":SCHEMA,"previous":previous,"requested":requested,
            "required_evidence_kind":kind,"transition_applied":False,
            "native_evidence_authenticated":False,"execution_allowed":False,"grants_authority":False}

def transport_observation(*,acknowledged):
    if type(acknowledged) is not bool:
        raise ValueError("invalid_transport_observation")
    return {"schema":SCHEMA,"outcome":"uncertain","transport_acknowledged":acknowledged,
            "execution_confirmed":False,"postcondition_verified":False,
            "success_verified":False,"retry_safe":False,"transition_applied":False,
            "grants_authority":False}

def review_outcome(row):
    state=row["review_state"]
    if state not in NATIVE_REVIEW_STATES or type(row["blockers"]) is not list:
        raise ValueError("invalid_decision_review_state")
    if row["blockers"] and state!="blocked":
        raise ValueError("decision_outcome_blocker_mismatch")
    result={"schema":SCHEMA,"candidate_type":row["candidate_type"],
            "outcome":NATIVE_REVIEW_STATES[state],"review_state":state,
            "review_blocker_count":len(row["blockers"]),
            "authorization_verified":False,"execution_confirmed":False,
            "postcondition_verified":False,"success_verified":False,
            "execution_allowed":False,"grants_authority":False}
    return {**result,"receipt_sha256":digest(result)}

def verify_review_row(row):
    receipt=row["metrics"].get("decision_outcome")
    if receipt is not None and receipt!=review_outcome(row):
        raise ValueError("decision_outcome_receipt_mismatch")

def cycle_outcome(cycle):
    if cycle["action"]!={"status":"candidate_only","requires_human_approval":True,
                        "may_execute":False,"external_execution_performed":False}:
        raise ValueError("noncandidate_decision_outcome_denied")
    ev=cycle["evidence"]
    held=(ev["missing_information"]["prerequisites_unresolved"] is not False
          or ev["abstention"]["candidate_review_permitted"] is not True
          or ev["evidence_sufficiency"]["review_hold"] is not False
          or bool(cycle["contradiction_graph"]["count"]))
    result={"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"outcome":"deferred" if held else "proposed",
            "candidate_completed":True,"authorization_verified":False,
            "execution_confirmed":False,"postcondition_verified":False,
            "success_verified":False,"execution_allowed":False,"grants_authority":False}
    return {**result,"receipt_sha256":digest(result)}

def verify_cycle_outcome(cycle):
    expected=cycle_outcome(cycle)
    if expected!=cycle["evidence"]["decision_outcome"]:
        raise ValueError("decision_outcome_receipt_mismatch")
    return expected
