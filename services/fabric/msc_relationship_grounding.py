"""PR37-057: unreviewed relationship claims cannot establish accepted edges."""
import re

SCHEMA="MSC-COGNITIVE-RELATIONSHIP-GROUNDING-1.0"
_KEYS=frozenset({"relation","relations","relationship","relationships","edge","edges",
    "predicate","sourceid","targetid","fromid","toid","relatedto","dependson","parentof",
    "childof","spouseof","memberof","friendof","partnerof","acceptededge","confirmedrelationship"})

def relationship_key(key):
    compact=re.sub(r"[^a-z0-9]","",str(key).casefold())
    return compact in _KEYS or compact.startswith(("relationship","relationconfirmed","confirmedrelation","inferredrelation","acceptedrelation"))

def split_relationship_claims(observations):
    held=[]
    def clean(value,path):
        if type(value) is dict:
            result={}
            for key,item in value.items():
                if relationship_key(key):
                    held.append(".".join(path+[key]))
                else:
                    result[key]=clean(item,path+[key])
            return result
        if type(value) is list:
            return [clean(item,path+[str(i)]) for i,item in enumerate(value)]
        return value
    result=clean(observations,[])
    return result,{"schema":SCHEMA,"held_claim_count":len(held),
        "held_claim_paths":held[:200],"accepted_scoped_edges":[],"scope_verified":False,
        "free_text_relationship_resolved":False,"inference_performed":False,"grants_authority":False}

def hold_legacy_edges(relations):
    return [],{"schema":SCHEMA,"candidate_edges_held":len(relations),
        "status":"unreviewed_edges_held" if relations else "no_candidate_edges",
        "accepted_edges":0,"scope_verified":False,"source_grants_verified":False,
        "inference_performed":False,"grants_authority":False}
