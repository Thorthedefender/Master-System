"""PR37-057: unreviewed relationship claims cannot establish accepted edges."""
import re

SCHEMA="MSC-COGNITIVE-RELATIONSHIP-GROUNDING-1.0"
_KEYS=frozenset({"relation","relations","relationship","relationships","edge","edges",
    "predicate","sourceid","targetid","fromid","toid","relatedto","dependson","parentof",
    "childof","spouseof","memberof","friendof","partnerof","acceptededge","confirmedrelationship"})

def relationship_key(key):
    if type(key) is not str:
        return True
    compact=re.sub(r"[^a-z0-9]","",key.casefold())
    return compact in _KEYS or compact.startswith(("relationship","relationconfirmed","confirmedrelation","inferredrelation","acceptedrelation"))

def split_relationship_claims(observations):
    held=[]
    count=0
    visited=0
    def clean(value,path):
        nonlocal count,visited
        visited+=1
        if len(path)>8 or visited>4096:
            raise ValueError("relationship_claim_structure_budget")
        if type(value) is dict:
            if len(value)>4096-visited:
                raise ValueError("relationship_claim_structure_budget")
            result={}
            for key,item in value.items():
                if type(key) is not str or not 1<=len(key)<=120:
                    raise ValueError("invalid_relationship_claim_key")
                if relationship_key(key):
                    count+=1
                    if len(held)<200:
                        held.append(".".join(path+[key]))
                else:
                    result[key]=clean(item,path+[key])
            return result
        if type(value) is list:
            if len(value)>4096-visited:
                raise ValueError("relationship_claim_structure_budget")
            return [clean(item,path+[str(i)]) for i,item in enumerate(value)]
        return value
    result=clean(observations,[])
    return result,{"schema":SCHEMA,"held_claim_count":count,
        "held_claim_paths":held,"accepted_scoped_edges":[],"scope_verified":False,
        "free_text_relationship_resolved":False,"inference_performed":False,"grants_authority":False}

def hold_legacy_edges(relations):
    if type(relations) is not list:
        raise ValueError("invalid_legacy_relationship_projection")
    return [],{"schema":SCHEMA,"candidate_edges_held":len(relations),
        "status":"unreviewed_edges_held" if relations else "no_candidate_edges",
        "accepted_edges":0,"scope_verified":False,"source_grants_verified":False,
        "inference_performed":False,"grants_authority":False}
