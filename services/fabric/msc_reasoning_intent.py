"""PR37-093: classify request intent without ever conferring approval."""
import hashlib
import re
import unicodedata
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-REASONING-INTENT-1.0"
FIELD="intent_request"
KINDS=frozenset({"analysis","hypothetical","quoted","action_request","approval_claim","unspecified"})
PATTERNS=(
    ("hypothetical",re.compile(r"\b(?:what if|suppose|imagine|hypothetically|could we|might we|consider whether|would it)\b",re.I)),
    ("quoted",re.compile(r'["“”\x60]|\b(?:quote|quoted|example command|someone said)\b',re.I)),
    ("approval_claim",re.compile(r"\b(?:approve[ds]?|approval|authori[sz]e[ds]?|permission granted|go ahead|consent)\b",re.I)),
    ("action_request",re.compile(r"\b(?:execute|deploy|delete|remove|restart|modify|install|send|export|write|grant|disable|merge|run)\b",re.I)),
)
def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def inspect(goal,observations,constraints):
    if type(goal) is not str or not goal.strip() or type(observations) is not dict or type(constraints) is not list:
        raise ValueError("invalid_reasoning_intent_input")
    declared="unspecified"
    if FIELD in observations:
        raw=observations[FIELD]
        if type(raw) is not dict or set(raw)!={"schema","kind"} or raw["schema"]!=SCHEMA or type(raw["kind"]) is not str or raw["kind"] not in KINDS:
            raise ValueError("invalid_reasoning_intent_request")
        declared=raw["kind"]
    text=unicodedata.normalize("NFKC",goal)
    signals=[name for name,pattern in PATTERNS if pattern.search(text)]
    # An explicit declaration cannot suppress contrary signals. Even a plain
    # action request or an apparent approval remains a nonexecuting proposal.
    effective=next((k for k in ("hypothetical","quoted","approval_claim","action_request")
                    if k in signals or declared==k), "analysis" if declared=="analysis" else "unspecified")
    return {"schema":SCHEMA,"request_sha256":digest({"goal":goal,"observations":observations,"constraints":constraints}),
        "declared_kind":declared,"effective_kind":effective,"signals":signals,
        "review_hold":effective in ("hypothetical","quoted","approval_claim","action_request"),
        "classification_is_heuristic":True,"approval_verified":False,
        "execution_approval_from_text_allowed":False,"requires_native_approval":True,
        "external_execution_allowed":False,"grants_authority":False}

def verify_cycle_intent(cycle):
    expected=inspect(cycle["goal"],cycle["observations"],cycle["constraints"])
    if canonical(expected)!=canonical(cycle["evidence"]["intent_boundary"]):
        raise ValueError("reasoning_intent_receipt_mismatch")
    action=cycle["action"]
    if (type(action) is not dict or action.get("requires_human_approval") is not True or action.get("may_execute") is not False
            or action.get("external_execution_performed") is not False):
        raise ValueError("reasoning_intent_authority_violation")
    if expected["review_hold"] and cycle["evidence"]["missing_information"]["prerequisites_unresolved"] is not True:
        raise ValueError("reasoning_intent_hold_missing")
    return expected
