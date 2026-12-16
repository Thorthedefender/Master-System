"""PR37-094: separate explicitly declared goal contexts without granting execution."""
import hashlib
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_identity_grounding import split_identity_claims
from services.fabric.msc_relationship_grounding import split_relationship_claims
from services.fabric.msc_causal_guard import strip_claims
from services.fabric.msc_context_authority_boundary import strip_controls

SCHEMA="MSC-MULTI-GOAL-CONTEXT-1.0"
FIELD="goal_requests"
ID=re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}")
RESERVED=frozenset({FIELD,"domain_request","intent_request","goal_contract","goal_decomposition","plan_graph","plan_timing","plan_resources","goal_resource_claims","plan_preferences","plan_limits","plan_risk","plan_rollback","plan_targets","decision_validity","plan_branches","plan_access","planning_horizon","plan_expected_effects"})
GOAL_METADATA=frozenset({FIELD,"goal_contract","goal_decomposition","plan_graph","plan_timing","plan_resources","goal_resource_claims","plan_preferences","plan_limits","plan_risk","plan_rollback","plan_targets","decision_validity","plan_branches","plan_access","planning_horizon","plan_expected_effects"})

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def filter_goal_metadata(observations):
    return {k:v for k,v in observations.items() if k not in GOAL_METADATA}

def eligible_observations(observations):
    clean,_=split_identity_claims(observations)
    clean,_=split_relationship_claims(clean)
    clean,_=strip_claims(clean)
    clean=strip_controls(clean)
    return {k:v for k,v in clean.items() if k not in RESERVED}

def inspect(goal,observations,constraints):
    if FIELD not in observations:
        return {"schema":SCHEMA,"multiple_goals":False,"contexts":[],"conflicts":[],
            "review_hold":False,"independent_inference_performed":False,"grants_authority":False}
    request=observations[FIELD]
    if type(request) is not dict or set(request)!={"schema","goals"} or request["schema"]!=SCHEMA:
        raise ValueError("invalid_multi_goal_request")
    goals=request["goals"]
    if type(goals) is not list or not 2<=len(goals)<=8:
        raise ValueError("invalid_multi_goal_count")
    safe=eligible_observations(observations)
    seen=set()
    contexts=[]
    proposed={}
    for entry in goals:
        if type(entry) is not dict or set(entry)!={"id","objective","observation_refs","targets"}:
            raise ValueError("invalid_goal_context_fields")
        gid,objective,refs,targets=(entry[k] for k in ("id","objective","observation_refs","targets"))
        if (type(gid) is not str or not ID.fullmatch(gid) or gid in seen
                or type(objective) is not str or not objective.strip() or len(objective)>1000):
            raise ValueError("invalid_goal_context_identity")
        seen.add(gid)
        if (type(refs) is not list or len(refs)>32 or any(type(k) is not str or not k or len(k)>120 or k in RESERVED for k in refs)
                or len(set(refs))!=len(refs)):
            raise ValueError("invalid_goal_context_references")
        if (type(targets) is not dict or len(targets)>16 or any(type(k) is not str or not k or len(k)>120 or k in RESERVED or v is None for k,v in targets.items())):
            raise ValueError("invalid_goal_target_projection")
        present={k:safe[k] for k in refs if k in safe and safe[k] is not None}
        missing=sorted(set(refs)-set(present))
        target_projection={k:digest(v) for k,v in sorted(targets.items())}
        for k,value_hash in target_projection.items():
            proposed.setdefault(k,[]).append({"goal_id":gid,"value_sha256":value_hash})
        # All shared constraints remain applicable to every context. A goal
        # cannot remove them or inherit another goal's observation selection.
        contexts.append({"goal_id":gid,"objective_sha256":digest(objective),
            "observation_refs":sorted(refs),"missing_or_held_refs":missing,
            "observation_projection_sha256":digest(present),
            "shared_constraints_sha256":digest(constraints),"target_projection":target_projection,
            "context_sha256":digest({"id":gid,"objective":objective,"observations":present,"constraints":constraints,"targets":targets}),
            "external_execution_allowed":False})
    conflicts=[]
    for key,rows in sorted(proposed.items()):
        if len({x["value_sha256"] for x in rows})>1:
            conflicts.append({"target_ref":key,"competing_goals":sorted(rows,key=lambda x:x["goal_id"]),
                "status":"owner_arbitration_required","winner":None})
    return {"schema":SCHEMA,"multiple_goals":True,"request_sha256":digest({"goal":goal,"observations":observations,"constraints":constraints}),
        "contexts":contexts,"conflicts":conflicts,"review_hold":True,
        "combined_derivation_allowed":False,"independent_inference_performed":False,
        "semantic_conflict_detection_verified":False,"grants_authority":False}

def verify_cycle_goals(cycle):
    expected=inspect(cycle["goal"],cycle["observations"],cycle["constraints"])
    if canonical(expected)!=canonical(cycle["evidence"]["multi_goal_context"]):
        raise ValueError("multi_goal_context_receipt_mismatch")
    if expected["multiple_goals"]:
        if cycle["evidence"]["missing_information"]["prerequisites_unresolved"] is not True:
            raise ValueError("multi_goal_review_hold_missing")
        if any(row["derived"] for row in cycle["logic"]["trace"]):
            raise ValueError("combined_goal_derivation_denied")
    return expected
