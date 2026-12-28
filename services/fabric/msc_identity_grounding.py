"""PR37-056: raw structured identity claims are not confirmed evidence."""
import re

SCHEMA="MSC-COGNITIVE-IDENTITY-GROUNDING-1.0"
_KEYS=frozenset({"name","alias","aliases","person","people","identity","identities","subject","participant","participants",
    "personid","personref","identityid","identityref","confirmedidentity","confirmedperson","canonicalpersonid",
    "displayname","fullname","firstname","lastname","actorpersonid","subjectid","subjectref","participantid",
    "identityconfirmed","identitybinding","identityresolved","resolvedpersonid","primarysubject","identityverified"})


def identity_key(key):
    if type(key) is not str:
        return True
    compact=re.sub(r"[^a-z0-9]","",key.casefold())
    return compact in _KEYS or compact.startswith(("identity","person","canonicalperson","confirmedperson","resolvedperson"))


def split_identity_claims(observations):
    """Remove structured identity claims before logic and retrieval premises.

    The original report remains in the persisted caller observation envelope.
    Free-text names are not detected or mapped; no native identity lookup occurs.
    """
    held=[]
    count=0
    visited=0
    def clean(value,path):
        nonlocal count,visited
        visited+=1
        if len(path)>8 or visited>4096:
            raise ValueError("identity_claim_structure_budget")
        if type(value) is dict:
            if len(value)>4096-visited:
                raise ValueError("identity_claim_structure_budget")
            out={}
            for k,v in value.items():
                if type(k) is not str or not 1<=len(k)<=120:
                    raise ValueError("invalid_identity_claim_key")
                if identity_key(k):
                    count+=1
                    if len(held)<200:
                        held.append(".".join(path+[k]))
                else:
                    out[k]=clean(v,path+[k])
            return out
        if type(value) is list:
            if len(value)>4096-visited:
                raise ValueError("identity_claim_structure_budget")
            return [clean(v,path+[str(i)]) for i,v in enumerate(value)]
        return value
    clean_observations=clean(observations,[])
    return clean_observations,{"schema":SCHEMA,"status":"unresolved_claims" if held else "no_structured_claims",
        "held_claim_paths":held,"held_claim_count":count,"confirmed_bindings":[],
        "identity_lookup_performed":False,"scope_verified":False,"free_text_identity_resolved":False,
        "grants_authority":False}
