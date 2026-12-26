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
    if type(row) is not dict or not {"review_score","candidate_type","review_state","candidate_id","metrics"}<=set(row) or any(row.get(k,False) is not False for k in ("execution_allowed","dispatch_allowed","grants_authority")):
        raise ValueError("invalid_review_priority_candidate")
    score=row["review_score"]
    if type(score) not in (int,float) or not 0<=score<=1 or not math.isfinite(score):
        raise ValueError("invalid_review_priority_score")
    ctype,state=row["candidate_type"],row["review_state"]
    if ctype not in TYPES or state not in STATES or type(row["candidate_id"]) is not str or not 1<=len(row["candidate_id"])<=160 or type(row["metrics"]) is not dict:
        raise ValueError("invalid_review_priority_candidate")
    if any(row["metrics"].get(k,False) is not False for k in ("execution_allowed","dispatch_allowed","grants_authority")):
        raise ValueError("invalid_review_priority_metrics_authority")
    receipt=row["metrics"].get("review_priority")
    if receipt is None:
        # Historical rows have no policy receipt. Preserve score ordering but
        # never place a blocked row above an eligible review.
        return (4 if state=="blocked" else 3,-score,ctype,row["candidate_id"])
    if type(receipt) is not dict or not {"safety_hold","explicit_objective"}<=set(receipt):
        raise ValueError("review_priority_receipt_mismatch")
    expected=priority(ctype,state,safety_hold=receipt["safety_hold"],
                      explicit_objective=receipt["explicit_objective"])
    if (type(receipt) is not dict or type(receipt.get("tier")) is not int
        or any(type(receipt.get(k)) is not bool for k in ("safety_hold","explicit_objective","owner_identity_verified","execution_allowed","grants_authority"))
        or receipt!=expected):
        raise ValueError("review_priority_receipt_mismatch")
    # Stable native candidate type before random persistence ID.
    return (receipt["tier"],-score,ctype,row["candidate_id"])

def ordered(rows):
    if type(rows) not in (list,tuple) or len(rows)>16:
        raise ValueError("review_priority_candidate_budget")
    ranked=sorted(rows,key=order_key)
    if len({r["candidate_id"] for r in ranked})!=len(ranked):
        raise ValueError("duplicate_review_priority_candidate")
    return ranked

QUEUE_SCHEMA="MSC-REVIEW-FAIR-QUEUE-1.0"
MAX_MATRICES=32
MAX_QUEUE=128

def fair_queue(matrices,*,after_matrix=None,limit=16):
    """Read-only tier-preserving round-robin across distinct native matrices.

    A queue cursor never elevates a safety-held candidate, removes a blocker,
    admits a new objective or grants any scheduling/dispatch authority.
    """
    if type(matrices) is not list or len(matrices)>MAX_MATRICES:
        raise ValueError("review_fair_queue_matrix_budget")
    if type(limit) is not int or not 1<=limit<=MAX_QUEUE:
        raise ValueError("review_fair_queue_limit")
    if after_matrix is not None and (type(after_matrix) is not str or len(after_matrix)>160):
        raise ValueError("invalid_review_fair_queue_cursor")
    groups={};ids=set();candidate_ids=set();total=0
    for matrix in matrices:
        if (type(matrix) is not dict or type(matrix.get("matrix_id")) is not str
            or not 1<=len(matrix["matrix_id"])<=160 or matrix["matrix_id"] in ids
            or type(matrix.get("candidates")) is not list
            or len(matrix["candidates"])>4):
            raise ValueError("invalid_review_fair_queue_matrix")
        ids.add(matrix["matrix_id"])
        entries=ordered(matrix["candidates"])
        if any(r["candidate_id"] in candidate_ids for r in entries):
            raise ValueError("duplicate_review_priority_candidate")
        candidate_ids.update(r["candidate_id"] for r in entries)
        total+=len(entries)
        if total>MAX_QUEUE:
            raise ValueError("review_fair_queue_candidate_budget")
        if entries:
            groups[matrix["matrix_id"]]=entries
    ordered_ids=sorted(groups)
    if after_matrix is not None and after_matrix not in groups:
        raise ValueError("review_fair_queue_cursor_not_retained")
    if after_matrix is not None and after_matrix in ordered_ids:
        i=ordered_ids.index(after_matrix)
        ordered_ids=ordered_ids[i+1:]+ordered_ids[:i+1]
    # Policy tier is always dominant. Within each tier, advance one
    # candidate per matrix per round, so one matrix cannot monopolize review.
    result=[]
    for tier in range(5):
        pending={mid:[r for r in groups[mid] if order_key(r)[0]==tier] for mid in ordered_ids}
        while any(pending.values()) and len(result)<limit:
            for mid in ordered_ids:
                if pending[mid] and len(result)<limit:
                    row=pending[mid].pop(0)
                    result.append({"matrix_id":mid,"candidate_id":row["candidate_id"],
                        "candidate_type":row["candidate_type"],"review_state":row["review_state"],
                        "tier":tier,"score":row["review_score"],"dispatch_allowed":False})
    return {"schema":QUEUE_SCHEMA,"selected":result,"total_native_candidates":total,
        "returned":len(result),"truncated":len(result)<total,
        "next_after_matrix":result[-1]["matrix_id"] if result else after_matrix,
        "fairness_scope":"bounded_recent_native_matrices","diagnostic_only":True,"durable_progress_cursor":False,"cross_project_guarantee":False,
        "owner_objective_authenticated":False,"progress_guaranteed":False,
        "safety_tiers_preserved":True,"execution_allowed":False,"grants_authority":False}
