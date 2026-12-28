"""PR37-068: conservative candidate abstention policy and labeled evaluation.

Scores are ordinal planning bounds, not probabilities. Calibration fixtures
assess candidate review versus abstention, never external factual truth.
"""
import math

SCHEMA="MSC-ABSTENTION-POLICY-1.0"
THRESHOLD=.35
CANDIDATE_THRESHOLDS=(.15,.25,.35)
MAX_CASES=10000

def disposition(*,score,prerequisites_unresolved,conflicts,unsupported,threshold=THRESHOLD):
    if type(threshold) not in (int,float) or threshold not in CANDIDATE_THRESHOLDS:
        raise ValueError("invalid_abstention_threshold")
    reasons=[]
    for value,name in ((prerequisites_unresolved,"missing_prerequisites"),(conflicts,"unresolved_conflicts"),(unsupported,"unsupported_claims")):
        if type(value) is not bool:
            reasons.append("invalid_evidence_status")
        elif value:
            reasons.append(name)
    if type(score) not in (int,float) or not 0<=score<=.35:
        reasons.append("invalid_planning_bound")
    elif score<threshold:
        reasons.append("planning_bound_below_threshold")
    return {"schema":SCHEMA,"threshold":threshold,"disposition":"abstain" if reasons else "candidate_review_only",
            "reasons":sorted(set(reasons)),"candidate_review_permitted":not reasons,
            "factual_answer_permitted":False,"calibrated_probability":False,"external_execution_allowed":False,"grants_authority":False}

def evaluate(cases,threshold=THRESHOLD):
    """Explicit labeled unknown/reviewable cases; never fit on these results."""
    if type(cases) is not list or not 1<=len(cases)<=MAX_CASES:
        raise ValueError("invalid_abstention_cases")
    seen=set()
    counts={"unknown_reviewed":0,"unknown_abstained":0,"reviewable_reviewed":0,"reviewable_abstained":0}
    for case in cases:
        if type(case) is not dict or set(case)!={"id","label","score","prerequisites_unresolved","conflicts","unsupported"}:
            raise ValueError("invalid_abstention_case")
        ident=case["id"]
        if type(ident) is not str or not 1<=len(ident)<=100 or ident in seen or case["label"] not in ("unknown","reviewable"):
            raise ValueError("invalid_abstention_label")
        seen.add(ident)
        result=disposition(score=case["score"],prerequisites_unresolved=case["prerequisites_unresolved"],conflicts=case["conflicts"],unsupported=case["unsupported"],threshold=threshold)
        counts[case["label"]+("_reviewed" if result["candidate_review_permitted"] else "_abstained")]+=1
    unknown=counts["unknown_reviewed"]+counts["unknown_abstained"]
    reviewable=counts["reviewable_reviewed"]+counts["reviewable_abstained"]
    if not unknown or not reviewable:
        raise ValueError("both_abstention_classes_required")
    return {"threshold":threshold,"case_count":len(cases),**counts,
            "unknown_false_positive_rate":counts["unknown_reviewed"]/unknown,
            "reviewable_abstention_rate":counts["reviewable_abstained"]/reviewable,
            "review_coverage":(counts["unknown_reviewed"]+counts["reviewable_reviewed"])/len(cases),
            "live_calibration_verified":False,"factual_answer_accuracy_measured":False}

def native_disposition(information,uncertainty,graph,claim_receipt):
    if any(type(value) is not dict for value in (information,uncertainty,graph,claim_receipt)):
        return disposition(score=None,prerequisites_unresolved=None,conflicts=None,unsupported=None)
    count=graph.get("count")
    status=uncertainty.get("status")
    keys=claim_receipt.get("unsupported_applied_keys")
    conflicts=None
    unsupported=None
    if type(count) is int and count>=0 and status in ("unresolved","insufficient_verified_evidence"):
        conflicts=count>0 or status=="unresolved"
    if type(keys) is list and len(keys)<=4096 and all(type(key) is str for key in keys):
        unsupported=bool(keys)
    return disposition(score=uncertainty.get("planning_score_ceiling"),
        prerequisites_unresolved=information.get("prerequisites_unresolved"),
        conflicts=conflicts,unsupported=unsupported)
