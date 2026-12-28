"""PR37-101: canonical, non-authorizing goal contract and typed completion checks."""
import hashlib
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_constraint_verification import parse,check,projection
from services.fabric.msc_reasoning_request import SOURCE_LANES
from services.fabric.msc_reasoning_intent import inspect as inspect_intent

SCHEMA="MSC-NORMALIZED-GOAL-1.0"
FIELD="goal_contract"
MAX_CHECKS=16
RESERVED={"plan_expected_effects","planning_horizon","plan_access","plan_branches","decision_validity","plan_targets","plan_rollback","plan_risk","plan_limits","plan_preferences","goal_resource_claims","plan_resources","plan_timing","plan_graph","goal_contract","goal_decomposition","goal_requests","intent_request","domain_request","numerical_checks","temporal_checks",
          "confidence","goal","memory_matches","differentiated_memory_matches","associative_memory_matches","world_entities","world_relations",
          "world_relevant_entities","world_open_predictions","world_resolved_predictions","world_average_prediction_error","requires_human_approval"}

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def completion_specs(specs):
    if type(specs) is not list or not 1<=len(specs)<=MAX_CHECKS:
        raise ValueError("invalid_goal_completion_checks")
    result=[]
    for spec in specs:
        if type(spec) is not dict:
            raise ValueError("invalid_goal_completion_check")
        encoded="hard:"+canonical(spec).decode("ascii")
        parsed=parse(encoded)
        if parsed is None or parsed["fact"] in RESERVED:
            raise ValueError("invalid_goal_completion_check")
        result.append(encoded)
    if len(set(result))!=len(result):
        raise ValueError("duplicate_goal_completion_check")
    return result

def normalize(goal,observations,constraints,scoped):
    request_sha=digest({"goal":goal,"observations":observations,"constraints":constraints})
    base={"schema":SCHEMA,"request_sha256":request_sha,"constraints_sha256":digest(constraints),
          "scope":"legacy-shared","source_lanes":list(SOURCE_LANES),"scope_admission_checked":scoped,
          "permission":"review_only","execution_allowed":False,"grants_authority":False}
    if FIELD not in observations:
        return {**base,"explicit":False,"outcome_sha256":digest(goal),"effect":"unspecified",
                "completion_checks":[],"review_hold":True,"reasons":["explicit_goal_contract_missing"]}
    raw=observations[FIELD]
    if (type(raw) is not dict or set(raw)!={"schema","outcome","scope","effect","permission","completion_checks"}
            or raw["schema"]!=SCHEMA or type(raw["outcome"]) is not str or not raw["outcome"].strip()
            or len(raw["outcome"])>1000 or raw["scope"]!="legacy-shared"
            or raw["effect"] not in ("read_only","write_requested") or raw["permission"]!="review_only"):
        raise ValueError("invalid_goal_contract")
    checks=completion_specs(raw["completion_checks"])
    reasons=[]
    if scoped is not True:
        reasons.append("explicit_scope_admission_required")
    if raw["effect"]=="write_requested":
        reasons.append("write_requires_native_approval")
    if inspect_intent(goal+"\n"+raw["outcome"],observations,constraints)["review_hold"]:
        reasons.append("ambiguous_or_action_intent")
    return {**base,"explicit":True,"outcome_sha256":digest(raw["outcome"]),"effect":raw["effect"],
            "completion_checks":checks,"review_hold":bool(reasons),"reasons":reasons}

def assess(goal,observations,constraints,scoped,facts):
    normalized=normalize(goal,observations,constraints,scoped)
    checks=check(normalized["completion_checks"],facts)
    matched=normalized["explicit"] and not checks["review_hold"]
    return {**normalized,"completion_receipt":checks,"completion_conditions_matched_in_projection":matched,
            "review_hold":normalized["review_hold"] or not matched,
            "actual_goal_completion_verified":False,"external_truth_verified":False}

def verify_cycle_goal(cycle):
    ev=cycle["evidence"]
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if canonical(expected)!=canonical(ev["normalized_goal"]):
        raise ValueError("normalized_goal_receipt_mismatch")
    return expected
