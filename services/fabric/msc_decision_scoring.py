"""PR37-112: versioned review scores with bounded sensitivity, not authority."""
import math
from types import MappingProxyType

SCHEMA="MSC-DECISION-SCORING-1.0"
# Named inputs and explicit coefficients preserve the previous scoring policy.
POLICY=MappingProxyType({
    "bounded_plan":(0.0,(("evidence_strength",.58),("world_calibration",.22),("certainty",.20),("conflict_penalty",-.55))),
    "resolve_conflicts":(.60,(("conflict_review_pressure",1.0),)),
    "evidence_first":(.45,(("uncertainty",.45),("conflict_penalty",.10))),
    "validate_world_model":(.40,(("world_error",.45),("open_predictions",.15))),
})
SENSITIVITY=.05

def unit(value):
    if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=1:
        raise ValueError("invalid_decision_factor")
    return float(value)

def score(candidate_type,factors,ceiling=None):
    if candidate_type not in POLICY:
        raise ValueError("unknown_decision_scoring_policy")
    intercept,weights=POLICY[candidate_type]
    if type(factors) is not dict or set(factors)!={key for key,_ in weights}:
        raise ValueError("invalid_decision_factor_set")
    if ceiling is not None:
        ceiling=unit(ceiling)
        if candidate_type!="bounded_plan" or ceiling>.35:
            raise ValueError("invalid_decision_score_ceiling")
    cap=1.0 if ceiling is None else ceiling
    def bounded(raw):
        return min(cap,max(0.0,raw))
    terms=[{"factor":k,"value":unit(factors[k]),"weight":w,"contribution":w*unit(factors[k])} for k,w in weights]
    raw=intercept+sum(t["contribution"] for t in terms)
    base=bounded(raw)
    changes=[]
    for t in terms:
        # Perturb one weight by +/- .05 in its existing direction;
        # no normalization or alteration of admission thresholds.
        w=t["weight"]
        low=max(0.0,w-SENSITIVITY) if w>=0 else w-SENSITIVITY
        high=w+SENSITIVITY if w>=0 else min(0.0,w+SENSITIVITY)
        scores=[bounded(raw+(v-w)*t["value"]) for v in (low,high)]
        changes.append({"factor":t["factor"],"lower_weight":low,"upper_weight":high,
            "min_score":min(scores),"max_score":max(scores)})
    return {"schema":SCHEMA,"candidate_type":candidate_type,"intercept":intercept,
        "factors":terms,"unclamped_score":raw,"score":base,"score_ceiling":ceiling,
        "sensitivity_weight_delta":SENSITIVITY,"sensitivity":changes,
        "sensitivity_is_one_factor_at_a_time":True,"policy_auto_adjusted":False,
        "hard_constraints_changed":False,"execution_allowed":False,"grants_authority":False}

def verify(receipt):
    if type(receipt) is not dict or receipt.get("schema")!=SCHEMA:
        raise ValueError("invalid_decision_scoring_receipt")
    factors=receipt.get("factors")
    if type(factors) is not list or len(factors)>4:
        raise ValueError("invalid_decision_scoring_receipt")
    expected=score(receipt["candidate_type"],{r["factor"]:r["value"] for r in factors},receipt["score_ceiling"])
    if expected!=receipt:
        raise ValueError("decision_scoring_receipt_mismatch")
    return expected

def verify_row(row):
    receipt=row["metrics"].get("decision_scoring")
    if receipt is None:
        return
    expected=verify(receipt)
    if expected["candidate_type"]!=row["candidate_type"] or expected["score"]!=row["review_score"]:
        raise ValueError("decision_scoring_row_mismatch")
    if row["blockers"] and row["review_state"]!="blocked":
        raise ValueError("decision_blocker_disposition_mismatch")
