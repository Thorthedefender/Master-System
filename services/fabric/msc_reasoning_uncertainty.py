"""PR37-064: dependency-conservative planning support, not probability.

All legacy shared records may depend on one another. Never sum source credit,
infer statistical independence, or interpret missing evidence as disproof.
"""
import math
from services.fabric.msc_evidence_lineage import group_evidence

SCHEMA="MSC-COGNITIVE-UNCERTAINTY-1.0"
MAX_RECORDS=20


def unit(value):
    if type(value) not in (int,float) or not 0<=value<=1:
        return 0.0
    return float(value)


def floor_band(value):
    return math.floor((max(0.0,min(1.0,value))+1e-12)*20)/20


def initial_support(memory,reasoning,world_error):
    if type(world_error) not in (int,float) or not 0<=world_error<=1:
        raise ValueError("invalid_uncertainty_world_error")
    if type(memory) is not dict or type(reasoning) is not dict:
        raise ValueError("uncertainty_record_invalid")
    records=[]
    for lane,items in (("memory",memory.get("items",[])),("association",reasoning.get("associations",[]))):
        if type(items) is not list or len(items)>10:
            raise ValueError("uncertainty_record_budget")
        for item in items:
            if type(item) is not dict:
                raise ValueError("uncertainty_record_invalid")
            # Relevance is only a limiting factor, never factual corroboration.
            score=unit(item.get("retrieval_score") if lane=="memory" else item.get("score"))
            if lane=="memory":
                score=min(score,unit(item.get("confidence")))
            records.append(score)
    if len(records)>MAX_RECORDS:
        raise ValueError("uncertainty_record_budget")
    # Unknown dependency structure: treat every retained record as possibly
    # dependent. A repeated or additional record cannot lift an existing bound.
    base=min(records,default=0.0)
    upper=floor_band(min(.35,base)*(1-.25*unit(world_error)))
    return {"schema":SCHEMA,"initial_planning_score_ceiling":upper,
            "retained_record_count":len(records),"evidence_lineage":group_evidence(memory,reasoning),"possible_dependency_groups":1 if records else 0,
            "independent_authenticated_sources":0,"independence_verified":False,
            "source_repetition_credit":False,"statistical_probability":False,
            "calibrated_probability_interval":None,"world_error_factor":1-.25*unit(world_error),
            "grants_authority":False}


def _valid_initial(initial):
    return (type(initial) is dict and initial.get("schema")==SCHEMA
            and initial.get("statistical_probability") is False
            and initial.get("independence_verified") is False
            and initial.get("grants_authority") is False
            and initial.get("source_repetition_credit") is False
            and type(initial.get("initial_planning_score_ceiling")) in (int,float)
            and 0<=initial["initial_planning_score_ceiling"]<=.35)


def propagate(initial,*,gaps,conflict_count,derivations_held):
    if not _valid_initial(initial):
        raise ValueError("invalid_uncertainty_receipt")
    if type(gaps) is not list or type(conflict_count) is not int or conflict_count<0 or type(derivations_held) is not bool:
        raise ValueError("invalid_uncertainty_projection")
    reasons=["unverified_source_independence","unverified_calibration"]
    upper=unit(initial["initial_planning_score_ceiling"])
    if gaps:
        upper=min(upper,.25)
        reasons.append("context_evidence_gaps")
    if conflict_count or derivations_held:
        upper=min(upper,.15)
        reasons.append("unresolved_competing_claims")
    upper=floor_band(upper)
    return {**initial,"planning_score_ceiling":upper,"planning_score_lower_bound":0.0,
            "bound_kind":"conservative_policy_score_not_probability",
            "status":"unresolved" if conflict_count or derivations_held else "insufficient_verified_evidence",
            "reasons":reasons,"contradiction_count":conflict_count,
            "missing_evidence_is_negative_evidence":False,"factual_confidence_verified":False}


def decision_bound(cycle):
    receipt=cycle.get("uncertainty")
    if receipt is None:
        return None
    if (not _valid_initial(receipt)
            or type(receipt.get("planning_score_ceiling")) not in (int,float)
            or not 0<=receipt["planning_score_ceiling"]<=receipt["initial_planning_score_ceiling"]):
        raise ValueError("invalid_uncertainty_receipt")
    return min(unit(cycle.get("confidence")),receipt["planning_score_ceiling"])
