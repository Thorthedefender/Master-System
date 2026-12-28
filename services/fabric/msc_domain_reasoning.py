"""PR37-091: opt-in typed domain evidence, never domain authorization."""
import hashlib
import re
from types import MappingProxyType
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_context_manifest import ContextHold
from services.fabric.msc_reasoning_request import SOURCE_LANES

SCHEMA="MSC-DOMAIN-REASONING-1.0"
FIELD="domain_request"
REF=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,119}")
DOMAINS=MappingProxyType({
    "operational":("component_ref","reported_status"),
    "identity":("person_ref","reported_identity"),
    "relational":("source_id","predicate","target_id"),
    "learning":("example_ref","reported_outcome"),
})
STATUS={"healthy","degraded","unavailable","unknown"}
OUTCOME={"success","failure","unknown"}

def digest(v):
    return hashlib.sha256(canonical(v)).hexdigest()

def inspect(observations,scoped):
    if type(observations) is not dict or type(scoped) is not bool:
        raise ValueError("invalid_domain_request_metadata")
    if FIELD not in observations:
        return {"schema":SCHEMA,"domain":"generic_legacy","typed":False,"review_hold":False,
                "scope_admission_checked":scoped,"source_lanes":list(SOURCE_LANES),
                "domain_authority_verified":False,"grants_authority":False}
    if scoped is not True:
        raise ContextHold(["typed_domain_scope_admission_required"])
    request=observations[FIELD]
    if type(request) is not dict or set(request)!={"schema","domain","input"} or request["schema"]!=SCHEMA:
        raise ValueError("invalid_domain_request")
    domain=request["domain"]
    if type(domain) is not str or domain not in DOMAINS:
        raise ValueError("unsupported_reasoning_domain")
    data=request["input"]
    if type(data) is not dict or set(data)!=set(DOMAINS[domain]):
        raise ValueError("invalid_domain_input_fields")
    for key,value in data.items():
        if key=="reported_status":
            valid=type(value) is str and value in STATUS
        elif key=="reported_outcome":
            valid=type(value) is str and value in OUTCOME
        elif key=="reported_identity":
            valid=type(value) is str and 0<len(value.strip())<=200
        else:
            valid=type(value) is str and REF.fullmatch(value) is not None
        if not valid:
            raise ValueError("invalid_domain_input_value")
    if domain=="relational" and data["source_id"]==data["target_id"]:
        raise ValueError("self_referential_domain_edge")
    # Identity, edge and learning reports never become accepted facts or writes.
    return {"schema":SCHEMA,"domain":domain,"typed":True,"input_sha256":digest(data),
            "scope_admission_checked":True,"source_lanes":list(SOURCE_LANES),
            "review_hold":domain!="operational","domain_authority_verified":False,
            "identity_confirmed":False,"relationship_accepted":False,"learning_write_allowed":False,
            "external_execution_allowed":False,"grants_authority":False}

def verify_cycle_domain(cycle):
    expected=inspect(cycle["observations"],cycle["context_manifest"]["scope_admission_checked"])
    stored=cycle["evidence"]["domain_adapter"]
    if "native_evidence" in stored:
        from services.fabric.msc_native_domain_metadata import verify_native
        return verify_native(expected,stored)
    if canonical(expected)!=canonical(stored):
        raise ValueError("domain_adapter_receipt_mismatch")
    return expected
