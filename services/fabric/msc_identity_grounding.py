"""PR37-056: raw structured identity claims are not confirmed evidence."""
import re

SCHEMA="MSC-COGNITIVE-IDENTITY-GROUNDING-1.0"
_KEYS=frozenset({"name","alias","aliases","person","people","identity","identities","subject","participant","participants",
    "personid","personref","identityid","identityref","confirmedidentity","confirmedperson","canonicalpersonid",
    "displayname","fullname","firstname","lastname","actorpersonid","subjectid","subjectref","participantid",
    "identityconfirmed","identitybinding","identityresolved","resolvedpersonid","primarysubject","identityverified"})


def identity_key(key):
    compact=re.sub(r"[^a-z0-9]","",str(key).casefold())
    return compact in _KEYS or compact.startswith(("identity","person","canonicalperson","confirmedperson","resolvedperson"))


def split_identity_claims(observations):
    """Remove structured identity claims before logic and retrieval premises.

    The original report remains in the persisted caller observation envelope.
    Free-text names are not detected or mapped; no native identity lookup occurs.
    """
    held=[]
    def clean(value,path):
        if type(value) is dict:
            out={}
            for k,v in value.items():
                if identity_key(k):
                    held.append(".".join(path+[k]))
                else:
                    out[k]=clean(v,path+[k])
            return out
        if type(value) is list:
            return [clean(v,path+[str(i)]) for i,v in enumerate(value)]
        return value
    clean_observations=clean(observations,[])
    return clean_observations,{"schema":SCHEMA,"status":"unresolved_claims" if held else "no_structured_claims",
        "held_claim_paths":held[:200],"held_claim_count":len(held),"confirmed_bindings":[],
        "identity_lookup_performed":False,"scope_verified":False,"free_text_identity_resolved":False,
        "grants_authority":False}
