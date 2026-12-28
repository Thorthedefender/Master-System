"""PR37-072: structured causal claims are held, not inferred from association."""
import hashlib
import math
import re
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-CAUSAL-CLAIM-GUARD-1.0"
MAX_NODES=16384
MAX_HELD=256
MAX_DEPTH=64
_CAUSAL={"cause","causes","causedby","caused","causation","causal","effectof","rootcause","because",
         "causalclaim","causalclaims","causaleffect","causallink","causalrelationship","causalverified",
         "provescausation","confirmedcause","verifiedcause","causalinference","causalmechanism","causalconclusion"}
_ASSOCIATION={"correlation","correlated","correlatedwith","association","associatedwith","precedence",
              "precedes","before","after","temporalorder","eventorder","confounder","confounders"}

def key_kind(key):
    k=re.sub(r"[^a-z0-9]","",str(key).casefold())
    if k in _CAUSAL or k.startswith(("causal","rootcause","confirmedcause","verifiedcause","causedby","causeof")):
        return "causal"
    if k in _ASSOCIATION:
        return "association_or_precedence"
    return None

def causal_key(key):
    return key_kind(key)=="causal"

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def _validate_projection(value):
    stack=[(value,0)]
    seen=0
    while stack:
        item,depth=stack.pop()
        seen+=1
        if seen>MAX_NODES:
            raise ValueError("causal_guard_node_budget")
        if depth>MAX_DEPTH:
            raise ValueError("causal_guard_depth_budget")
        if type(item) is dict:
            if any(type(key) is not str for key in item):
                raise ValueError("invalid_causal_projection")
            children=item.values()
        elif type(item) is list:
            children=item
        elif item is None or type(item) in (str,int,bool) or (type(item) is float and math.isfinite(item)):
            continue
        else:
            raise ValueError("invalid_causal_projection")
        if len(children)+seen+len(stack)>MAX_NODES:
            raise ValueError("causal_guard_node_budget")
        stack.extend((child,depth+1) for child in children)


def strip_claims(value,*,lane="observation"):
    _validate_projection(value)
    held=[]
    associations=0
    visited=0
    omitted=0
    def walk(item,path):
        nonlocal visited,associations,omitted
        visited+=1
        if visited>MAX_NODES:
            raise ValueError("causal_guard_node_budget")
        if type(item) is dict:
            out={}
            for key,val in item.items():
                kind=key_kind(key)
                if kind=="causal":
                    if len(held)<MAX_HELD:
                        held.append({"lane":lane,"path":path+[key],"value_sha256":digest(val),"verified_cause":False})
                    else:
                        omitted+=1
                    continue
                if kind=="association_or_precedence":
                    associations+=1
                out[key]=walk(val,path+[key])
            return out
        if type(item) is list:
            return [walk(x,path+[i]) for i,x in enumerate(item)]
        return item
    cleaned=walk(value,[])
    return cleaned,{"held":held,"omitted":omitted,"association_or_precedence_count":associations}

def assess(observations,logical,world):
    if any(type(value) is not dict for value in (observations,logical,world)):
        raise ValueError("invalid_causal_projection")
    trace=logical.get("trace")
    entities=world.get("relevant_entities",[])
    if (type(trace) is not list or type(entities) is not list
            or len(trace)+len(entities)>MAX_NODES
            or any(type(row) is not dict or type(row.get("proposed")) is not dict
                   or "rule_id" not in row or "round" not in row for row in trace)
            or any(type(row) is not dict or type(row.get("state")) is not dict
                   or "entity_id" not in row for row in entities)):
        raise ValueError("invalid_causal_projection")
    _,obs=strip_claims(observations)
    rows=[]
    omitted=obs["omitted"]
    association_count=obs["association_or_precedence_count"]
    rows.extend(obs["held"])
    # Inspect all rule proposals, even those not admitted to the fact map.
    for rule in logical["trace"]:
        _,report=strip_claims(rule["proposed"],lane="rule_proposal")
        association_count+=report["association_or_precedence_count"]
        omitted+=report["omitted"]
        for item in report["held"]:
            if len(rows)<MAX_HELD:
                rows.append({**item,"rule_id":rule["rule_id"],"round":rule["round"]})
            else:
                omitted+=1
    for entity in world.get("relevant_entities",[]):
        _,report=strip_claims(entity["state"],lane="world_report")
        association_count+=report["association_or_precedence_count"]
        omitted+=report["omitted"]
        for item in report["held"]:
            if len(rows)<MAX_HELD:
                rows.append({**item,"entity_id":entity["entity_id"]})
            else:
                omitted+=1
    return {"schema":SCHEMA,"held_claims":rows,"omitted_claims":omitted,
            "association_or_precedence_count":association_count,"review_hold":bool(rows or omitted),
            "verified_cause_count":0,"required_evidence":["explicit causal hypothesis and temporal ordering",
            "independent evidence for mechanism or intervention","assessment of confounders and alternative explanations",
            "authorized independent review"],"correlation_proves_causation":False,
            "precedence_proves_causation":False,"intervention_dispatched":False,
            "free_text_causality_verified":False,"grants_authority":False}

def verify_cycle_causality(cycle):
    result=assess(cycle["observations"],cycle["logic"],cycle["world_context"])
    if result!=cycle["evidence"]["causal_guard"]:
        raise ValueError("causal_guard_stale")
    return result
