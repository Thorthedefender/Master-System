"""PR37-077: deterministic checks of explicit hard constraints, not self-attestation."""
import hashlib
import json
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_claim_verification import candidate_facts
from services.fabric.msc_step_consistency import filter_facts
from services.fabric.msc_causal_guard import strip_claims
from services.fabric.msc_identity_grounding import split_identity_claims
from services.fabric.msc_relationship_grounding import split_relationship_claims
from services.fabric.msc_rule_applicability import truth
from services.fabric.msc_context_authority_boundary import strip_controls
from services.fabric.msc_multi_goal_context import GOAL_METADATA

SCHEMA="MSC-HARD-CONSTRAINT-CHECK-1.0"
PREFIX="hard:"
MAX_CONSTRAINT_TEXT=32768
KEY=re.compile(r"[a-zA-Z0-9_.-]{1,120}")
OPS={"eq","neq","gt","gte","lt","lte","in","contains"}
DENIED={"constraintssatisfied","allconstraintssatisfied","constraintsverified","constraintsmet","constraintcheckpassed",
        "verified","success","passed","approved","authorized","mayexecute","executionenabled","externalexecutionperformed"}
def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise ValueError("duplicate_constraint_field")
        result[k]=v
    return result

def parse(text):
    if type(text) is not str or len(text)>MAX_CONSTRAINT_TEXT or not text.startswith(PREFIX):
        return None
    try:
        spec=json.loads(text[len(PREFIX):],object_pairs_hook=unique)
        if type(spec) is not dict or set(spec)!={"fact","op","value"}:
            return None
        key=spec["fact"]
        if (type(key) is not str or not KEY.fullmatch(key)
                or re.sub(r"[^a-z0-9]","",key.lower()) in DENIED
                or type(spec["op"]) is not str or spec["op"] not in OPS or spec["value"] is None):
            return None
        canonical(spec)
        return spec
    except (ValueError,TypeError,OverflowError,RecursionError):
        return None

def check(constraints,facts):
    if type(constraints) is not list or len(constraints)>128:
        raise ValueError("constraint_check_budget")
    if type(facts) is not dict or any(type(text) is not str for text in constraints):
        raise ValueError("invalid_constraint_projection")
    results=[]
    for i,text in enumerate(constraints):
        spec=parse(text)
        result=None if spec is None else truth(facts.get(spec["fact"]),spec["op"],spec["value"])
        results.append({"index":i,"constraint_sha256":digest(text),
            "fact":spec["fact"] if spec else None,
            "status":"satisfied_in_projection" if result is True else "violated" if result is False else "unverified",
            "reason":"unsupported_or_unstructured_constraint" if spec is None else "missing_or_incompatible_operand" if result is None else "deterministic_comparison",
            "actual_sha256":digest(facts[spec["fact"]]) if spec and spec["fact"] in facts else None})
    held=any(x["status"]!="satisfied_in_projection" for x in results)
    return {"schema":SCHEMA,"constraints_sha256":digest(constraints),"projection_sha256":digest(facts),
            "checks":results,"review_hold":held,"all_structured_checks_passed":not held,
            "plan_constraint_satisfaction_verified":False,"external_truth_verified":False,"grants_authority":False}

def projection(logical,evidence,graph,observations):
    values=filter_facts(candidate_facts(logical,evidence["claim_verification"]),evidence["step_consistency"])
    values,_=strip_claims(values)
    values=strip_controls(values)
    grounded,_=split_identity_claims(observations)
    grounded,_=split_relationship_claims(grounded)
    grounded,_=strip_claims(grounded)
    grounded=strip_controls(grounded)
    conflicts={g["address"][1] for g in graph["disagreements"] if len(g["address"])==2 and g["address"][0]=="cycle"}
    return {k:v for k,v in values.items() if k not in conflicts and k not in GOAL_METADATA and (k not in observations or k in grounded)
            and re.sub(r"[^a-z0-9]","",k.lower()) not in DENIED}

def verify_cycle_constraints(cycle):
    ev=cycle["evidence"]
    expected=check(cycle["constraints"],projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if expected!=ev["constraint_verification"]:
        raise ValueError("constraint_receipt_stale")
    return expected
