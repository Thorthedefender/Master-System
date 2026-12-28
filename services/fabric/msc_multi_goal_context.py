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
    if type(goal) is not str or not goal.strip() or type(observations) is not dict or type(constraints) is not list:
        raise ValueError("invalid_multi_goal_metadata")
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

INDEPENDENT_SCHEMA="MSC-INDEPENDENT-GOAL-INFERENCE-1.0"
MAX_INDEPENDENT_BYTES=131072
MAX_DERIVED_KEYS=64
MAX_TOTAL_CLAIMS=512

def infer(goal,observations,constraints,logical,*,verify=False):
    """Run each explicitly declared goal against the same pinned rule revision.

    Goal targets are desired values, never premises. No aggregate memory,
    other goal observations, native domain record, or prior goal conclusion
    enters an isolated seed. Results are candidate evidence only.
    """
    base=inspect(goal,observations,constraints)
    if not base["multiple_goals"]:
        return base
    from services.fabric.msc_rule_revision_replay import pin,compute,ENGINE
    from services.fabric.msc_replay_cache import verified_outcome
    from services.fabric.msc_reasoning_deadline import checkpoint
    from services.fabric.msc_evidence_envelope import SAFETY_KEYS
    from services.fabric.msc_identity_grounding import identity_key
    from services.fabric.msc_relationship_grounding import relationship_key
    from services.fabric.msc_causal_guard import causal_key
    from services.fabric.msc_context_authority_boundary import control_key
    from services.fabric.msc_constraint_verification import check
    from services.fabric.msc_rule_applicability import truth
    parent=logical["rule_replay_snapshot"]
    if (parent.get("engine")!=ENGINE or parent.get("native") is not True
        or parent.get("max_rounds")!=8 or parent.get("snapshot_sha256")!=digest({k:v for k,v in parent.items() if k!="snapshot_sha256"})
        or digest(parent["rules"])!=logical["rule_set_projection"]["sha256"]):
        raise ValueError("independent_goal_rule_revision_invalid")
    safe=eligible_observations(observations)
    restricted=set(RESERVED)|set(SAFETY_KEYS)|{"goal","native_domain_metadata","confidence"}
    def prohibited(k):
        return (k in restricted or identity_key(k) or relationship_key(k) or causal_key(k) or control_key(k))
    rows=[];claims={};count=0
    for entry,context in zip(observations[FIELD]["goals"],base["contexts"]):
        checkpoint()
        gid=entry["id"]
        selected={k:safe[k] for k in entry["observation_refs"] if k in safe and safe[k] is not None and not prohibited(k)}
        missing=sorted(set(entry["observation_refs"])-set(selected))
        seed={**selected,"goal":entry["objective"],"requires_human_approval":True,"may_execute":False}
        # Never manufacture an observation that was excluded from this goal.
        forbidden=set(observations)-set(selected)
        blocked=lambda k:prohibited(k) or k in forbidden
        derived={};provenance=[];snapshot=None;outcome=None
        if not missing:
            snapshot=pin(seed,parent["rules"],8,set(seed)|SAFETY_KEYS,blocked,True)
            outcome=verified_outcome(snapshot,compute) if verify else compute(snapshot)
            if outcome["rule_set_projection"]["sha256"]!=logical["rule_set_projection"]["sha256"]:
                raise ValueError("independent_goal_rule_revision_changed")
            for row in outcome["trace"]:
                for key,value in sorted(row["derived"].items()):
                    if key in seed or blocked(key) or key not in outcome["facts"] or digest(outcome["facts"][key])!=digest(value):
                        raise ValueError("independent_goal_derivation_invalid")
                    derived[key]=value
                    provenance.append({"key":key,"rule_id":row["rule_id"],"round":row["round"],"value_sha256":digest(value)})
            if len(derived)>MAX_DERIVED_KEYS:
                raise ValueError("independent_goal_derivation_capacity")
        count+=len(provenance)+len(entry["targets"])
        if count>MAX_TOTAL_CLAIMS:
            raise ValueError("independent_goal_claim_capacity")
        facts={**selected,**derived}
        checks=check(constraints,facts)
        targets=[]
        for key,wanted in sorted(entry["targets"].items()):
            actual=facts.get(key) if not prohibited(key) else None
            status=truth(actual,"eq",wanted)
            targets.append({"target_ref":key,"expected_sha256":digest(wanted),
                "candidate_sha256":digest(actual) if actual is not None else None,
                "status":"candidate_match" if status is True else "candidate_conflict" if status is False else "unverified"})
            claims.setdefault(key,[]).append({"goal_id":gid,"kind":"desired_target","value_sha256":digest(wanted)})
            if actual is not None:
                claims[key].append({"goal_id":gid,"kind":"local_candidate","value_sha256":digest(actual)})
        for key,value in sorted(derived.items()):
            if key not in entry["targets"]:
                claims.setdefault(key,[]).append({"goal_id":gid,"kind":"local_candidate","value_sha256":digest(value)})
        termination=outcome["reasoning_termination"]["reason"] if outcome else None
        material={"goal_id":gid,"context_sha256":context["context_sha256"],"selected_observation_sha256":digest(selected),
            "missing_or_held_refs":missing,"snapshot_sha256":snapshot["snapshot_sha256"] if snapshot else None,
            "outcome_sha256":digest(outcome) if outcome else None,
            "status":"HELD_MISSING_EVIDENCE" if missing else "HELD_LOCAL_CONFLICT_OR_LIMIT" if outcome["reasoning_termination"]["review_hold"] else "ISOLATED_CANDIDATE",
            "termination_reason":termination,"local_contested_keys":outcome["contradiction_guard"]["contested_keys"] if outcome else [],
            "candidate_derivations":derived,"derivation_provenance":provenance,
            "constraint_check":checks,"target_checks":targets,
            "cross_goal_fact_imported":False,"external_truth_verified":False,"execution_allowed":False,"grants_authority":False}
        rows.append({**material,"inference_sha256":digest(material)})
    conflicts=[]
    for key,items in sorted(claims.items()):
        if len({x["goal_id"] for x in items})<2 or len({x["value_sha256"] for x in items})<2:
            continue
        material={"target_ref":key,"claims":sorted(items,key=lambda x:(x["goal_id"],x["kind"],x["value_sha256"])),
            "status":"owner_arbitration_required","winner":None}
        conflicts.append({**material,"conflict_sha256":digest(material)})
    inferred={"schema":INDEPENDENT_SCHEMA,"rule_revision_sha256":logical["rule_set_projection"]["sha256"],
        "shared_constraints_sha256":digest(constraints),"goals":rows,"cross_goal_conflicts":conflicts,
        "all_contexts_evaluated":all(r["snapshot_sha256"] is not None for r in rows),
        "combined_facts_promoted":False,"automatic_winner":None,
        "external_truth_verified":False,"grants_authority":False}
    if len(canonical(inferred))>MAX_INDEPENDENT_BYTES:
        raise ValueError("independent_goal_receipt_capacity")
    return {**base,"independent_inference_performed":any(r["snapshot_sha256"] is not None for r in rows),
        "independent_inference":{**inferred,"receipt_sha256":digest(inferred)}}

def verify_cycle_goals(cycle):
    expected=inspect(cycle["goal"],cycle["observations"],cycle["constraints"])
    stored=cycle["evidence"]["multi_goal_context"]
    if type(stored) is not dict:
        raise ValueError("invalid_multi_goal_receipt")
    if "independent_inference" in stored:
        expected=infer(cycle["goal"],cycle["observations"],cycle["constraints"],cycle["logic"],verify=True)
    if canonical(expected)!=canonical(stored):
        raise ValueError("multi_goal_context_receipt_mismatch")
    if expected["multiple_goals"]:
        if cycle["evidence"]["missing_information"]["prerequisites_unresolved"] is not True:
            raise ValueError("multi_goal_review_hold_missing")
        if any(row["derived"] for row in cycle["logic"]["trace"]):
            raise ValueError("combined_goal_derivation_denied")
    return expected
