"""PR37-109: deterministic review ordering, separate from execution authority."""
import math

SCHEMA="MSC-REVIEW-PRIORITY-1.0"
TYPES={"resolve_conflicts","evidence_first","bounded_plan","validate_world_model"}
STATES={"blocked","evidence_needed","review_ready"}

def priority(candidate_type,review_state,*,safety_hold,explicit_objective):
    if candidate_type not in TYPES or review_state not in STATES:
        raise ValueError("invalid_review_priority_candidate")
    if type(safety_hold) is not bool or type(explicit_objective) is not bool:
        raise ValueError("invalid_review_priority_context")
    if review_state=="blocked":
        tier,reason=4,"blocked_candidate"
    elif safety_hold and candidate_type in ("resolve_conflicts","evidence_first"):
        tier,reason=0,"safety_or_prerequisite_review"
    elif candidate_type=="bounded_plan" and review_state=="review_ready" and explicit_objective:
        tier,reason=1,"explicit_admitted_objective_review"
    elif candidate_type in ("resolve_conflicts","evidence_first") or review_state=="evidence_needed":
        tier,reason=2,"evidence_review"
    elif candidate_type=="bounded_plan":
        tier,reason=2,"current_objective_review"
    else:
        tier,reason=3,"discretionary_model_review"
    return {"schema":SCHEMA,"tier":tier,"reason":reason,"safety_hold":safety_hold,
            "explicit_objective":explicit_objective,"owner_identity_verified":False,
            "execution_allowed":False,"grants_authority":False}

def order_key(row):
    score=row["review_score"]
    if type(score) not in (int,float) or not math.isfinite(score) or not 0<=score<=1:
        raise ValueError("invalid_review_priority_score")
    ctype,state=row["candidate_type"],row["review_state"]
    receipt=row["metrics"].get("review_priority")
    if receipt is None:
        # Historical rows have no policy receipt. Preserve score ordering but
        # never place a blocked row above an eligible review.
        return (4 if state=="blocked" else 3,-score,ctype,row["candidate_id"])
    expected=priority(ctype,state,safety_hold=receipt["safety_hold"],
                      explicit_objective=receipt["explicit_objective"])
    if receipt!=expected:
        raise ValueError("review_priority_receipt_mismatch")
    # Stable native candidate type before random persistence ID.
    return (receipt["tier"],-score,ctype,row["candidate_id"])

def ordered(rows):
    if len(rows)>16:
        raise ValueError("review_priority_candidate_budget")
    return sorted(rows,key=order_key)
