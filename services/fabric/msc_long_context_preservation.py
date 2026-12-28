"""PR37-092: independently verify retained mandatory long-context material."""
import hashlib
from services.fabric.msc_context_budget import canonical,LANES,MAX_CONTEXT_BYTES,SCHEMA as BUDGET_SCHEMA

SCHEMA="MSC-LONG-CONTEXT-PRESERVATION-1.0"

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def check(cycle):
    mandatory={k:cycle[k] for k in ("goal","observations","constraints")}
    if type(mandatory["goal"]) is not str or type(mandatory["observations"]) is not dict or type(mandatory["constraints"]) is not list:
        raise ValueError("long_context_mandatory_shape_invalid")
    budget=cycle["context_budget"]
    manifest=cycle["context_manifest"]
    if canonical(budget)!=canonical(manifest["context_budget"]) or budget["schema"]!=BUDGET_SCHEMA or budget["limit_bytes"]!=MAX_CONTEXT_BYTES:
        raise ValueError("long_context_budget_receipt_mismatch")
    optional={"memory":cycle["memory_recall"]["items"],"world":cycle["world_context"]["relevant_entities"],
              "association":cycle["associative_reasoning"]["associations"]}
    if any(type(v) is not list or len(v)>10 for v in optional.values()):
        raise ValueError("long_context_optional_projection_invalid")
    reserved=len(canonical({**mandatory,**{k:[] for k in LANES}}))
    allocated=len(canonical({**mandatory,**optional}))
    expected={"mandatory_sha256":digest(mandatory),"mandatory_reserved_bytes":reserved,
        "allocated_bytes":allocated,"remaining_bytes":MAX_CONTEXT_BYTES-allocated,
        "constraint_count":len(mandatory["constraints"]),"selected":{k:len(v) for k,v in optional.items()},
        "all_mandatory_retained":True}
    if allocated>MAX_CONTEXT_BYTES or any(canonical(budget[k])!=canonical(v) for k,v in expected.items()):
        raise ValueError("long_context_mandatory_budget_mismatch")
    # Every required record must exist once, with exact type-sensitive digest.
    required={("objective","goal"):digest(mandatory["goal"])}
    required.update({("constraint",str(i)):digest(v) for i,v in enumerate(mandatory["constraints"])})
    required.update({("observation",k):digest(v) for k,v in mandatory["observations"].items()})
    actual={}
    for row in manifest["items"]:
        if row["lane"] not in ("objective","constraint","observation"):
            continue
        key=(row["lane"],row["reference"])
        if key in actual:
            raise ValueError("long_context_duplicate_mandatory_record")
        actual[key]=row["observed_projection_sha256"]
    if actual!=required:
        raise ValueError("long_context_manifest_mandatory_mismatch")
    observations={}
    for row in cycle["evidence"]["observations"]:
        key=row["key"]
        if key in observations or row["verified"] is not False:
            raise ValueError("long_context_observation_evidence_invalid")
        observations[key]=row["value"]
    if canonical(observations)!=canonical(mandatory["observations"]):
        raise ValueError("long_context_observation_loss")
    return {"schema":SCHEMA,"mandatory_sha256":expected["mandatory_sha256"],
        "retained_optional_sha256":digest(optional),"required_manifest_count":len(required),
        "allocated_bytes":allocated,"all_mandatory_retained":True,
        "constraints_satisfied_verified":False,"semantic_comprehension_verified":False,
        "grants_authority":False}

def verify_cycle_long_context(cycle):
    expected=check(cycle)
    if canonical(expected)!=canonical(cycle["evidence"]["long_context_preservation"]):
        raise ValueError("long_context_preservation_stale")
    return expected
