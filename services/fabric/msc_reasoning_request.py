"""PR37-051: native reasoning preflight, no authority expansion.

The existing engine reads shared legacy fabrics, not project-isolated evidence.
The opt-in envelope can describe only that actual scope; it cannot narrow
or enlarge the engine's source access. Admission is not execution approval.
"""
import hashlib
import hmac
import json
import math
import os
import re
import secrets
from types import MappingProxyType

SCHEMA="MSC-MASTER-REASONING-REQUEST-1.0"
TOKEN_HASH_ENV="MSC_MASTER_REASONING_SCOPE_TOKEN_SHA256"
MAX_INPUT_BYTES=65536
MAX_WIRE_BYTES=131072
MAX_DEPTH=8
MAX_NODES=4096
MAX_GOAL=4000
MAX_CONSTRAINTS=32
MAX_OBSERVATIONS=200
NATIVE_BUDGET=MappingProxyType({"input_bytes":MAX_INPUT_BYTES,"memory_items":10,
                               "association_items":10,"world_scan_items":100,"logic_rounds":8})
SOURCE_LANES=("caller_observations","legacy_shared_memory","legacy_shared_world","legacy_shared_logic")
OUTPUT_SCHEMA="MSC-COGNITIVE-CYCLE-1.3"
_HEX=re.compile(r"[a-f0-9]{64}\Z")
_CACHE_SECRET=secrets.token_bytes(32)

def grant_binding(environ=None):
    expected=(os.environ if environ is None else environ).get(TOKEN_HASH_ENV,"")
    if type(expected) is not str or not _HEX.fullmatch(expected):
        return None
    return hmac.new(_CACHE_SECRET,expected.encode("ascii"),hashlib.sha256).hexdigest()


def _text(value,limit):
    if (type(value) is not str or not value.strip() or len(value)>limit
            or any(ord(c)<32 and c not in "\n\r\t" for c in value)):
        raise ValueError("invalid_reasoning_text")
    return value.strip()


def validate_inputs(goal,observations=None,constraints=None):
    goal=_text(goal,MAX_GOAL)
    observations={} if observations is None else observations
    constraints=[] if constraints is None else constraints
    if type(observations) is not dict or len(observations)>MAX_OBSERVATIONS:
        raise ValueError("invalid_reasoning_observations")
    if type(constraints) is not list or len(constraints)>MAX_CONSTRAINTS:
        raise ValueError("invalid_reasoning_constraints")
    constraints=[_text(v,1000) for v in constraints]
    count=0
    def visit(value,depth):
        nonlocal count
        count+=1
        if depth>MAX_DEPTH or count>MAX_NODES:
            raise ValueError("reasoning_input_structure_budget")
        if value is None or type(value) is bool:
            return
        if type(value) is int:
            if not -(2**63)<=value<2**63:
                raise ValueError("reasoning_integer_range")
            return
        if type(value) is float:
            if not math.isfinite(value):
                raise ValueError("reasoning_nonfinite_value")
            return
        if type(value) is str:
            if len(value)>4000 or any(ord(c)<32 and c not in "\n\r\t" for c in value):
                raise ValueError("reasoning_observation_text_budget")
            return
        if type(value) is list and len(value)<=64:
            for item in value:
                visit(item,depth+1)
            return
        if type(value) is dict and len(value)<=(MAX_OBSERVATIONS if depth==0 else 100):
            for key,item in value.items():
                if type(key) is not str or key!=_text(key,120 if depth==0 else 100):
                    raise ValueError("invalid_reasoning_observation_key")
                visit(item,depth+1)
            return
        raise ValueError("invalid_reasoning_observation_value")
    visit(observations,0)
    try:
        raw=json.dumps({"goal":goal,"constraints":constraints,"observations":observations},
                       sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
    except (TypeError,ValueError,UnicodeError,RecursionError):
        raise ValueError("invalid_reasoning_input") from None
    if len(raw)>MAX_INPUT_BYTES:
        raise ValueError("reasoning_input_byte_budget")
    return json.loads(raw),len(raw)


def read_cycle_body(headers, stream):
    """Strict bounded HTTP framing for the reasoning lane, before dispatch."""
    def values(key):
        if hasattr(headers,"get_all"):
            return headers.get_all(key,[])
        value=headers.get(key)
        return [] if value is None else [value]
    lengths=values("Content-Length")
    if (values("Transfer-Encoding") or values("Content-Encoding") or len(lengths)!=1 or type(lengths[0]) is not str
            or not re.fullmatch(r"[0-9]{1,6}",lengths[0])
            or not 1<=int(lengths[0])<=MAX_WIRE_BYTES):
        raise ValueError("invalid_reasoning_wire_length")
    types=values("Content-Type")
    if len(types)!=1 or type(types[0]) is not str or types[0].split(";",1)[0].strip().lower()!="application/json":
        raise ValueError("reasoning_json_required")
    raw=stream.read(int(lengths[0]))
    if len(raw)!=int(lengths[0]):
        raise ValueError("incomplete_reasoning_body")
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:
                raise ValueError("duplicate_reasoning_field")
            result[key]=value
        return result
    def constant(_):
        raise ValueError("reasoning_nonfinite_value")
    def finite_float(value):
        result=float(value)
        if not math.isfinite(result):
            raise ValueError("reasoning_nonfinite_value")
        return result
    try:
        result=json.loads(raw.decode("utf-8"),object_pairs_hook=unique,parse_constant=constant,
                          parse_float=finite_float)
    except (ValueError,UnicodeError,RecursionError,OverflowError):
        raise ValueError("invalid_reasoning_json") from None
    if type(result) is not dict:
        raise ValueError("invalid_reasoning_request")
    return result


def _authorize(headers,environ):
    expected=environ.get(TOKEN_HASH_ENV,"")
    if hasattr(headers,"get_all"):
        values=headers.get_all("Authorization",[])
    else:
        value=headers.get("Authorization")
        values=[] if value is None else [value]
    if (type(expected) is not str or not _HEX.fullmatch(expected) or len(values)!=1
            or type(values[0]) is not str or not values[0].startswith("Bearer ")):
        raise PermissionError("reasoning_scope_grant_required")
    token=values[0][7:]
    if not 32<=len(token)<=512 or not token.isascii() or any(ord(c)<33 or ord(c)>126 for c in token):
        raise PermissionError("reasoning_scope_grant_required")
    if not hmac.compare_digest(hashlib.sha256(token.encode("ascii")).hexdigest(),expected):
        raise PermissionError("reasoning_scope_grant_required")


def preflight_http(body,headers,*,environ=None):
    if type(body) is not dict:
        raise ValueError("invalid_reasoning_request")
    if set(body)-{"goal","observations","constraints","contract_revision","capability_id","adapter_revision","reasoning_request"}:
        raise ValueError("unknown_reasoning_request_field")
    inputs,size=validate_inputs(body.get("goal"),body.get("observations"),body.get("constraints"))
    explicit="reasoning_request" in body
    binding=None
    domain_binding=None
    completed_reuse=False
    if explicit:
        if type(body.get("contract_revision")) is not int or body["contract_revision"]!=1:
            raise ValueError("reasoning_explicit_contract_required")
        if not {"goal","observations","constraints"}<=set(body) or type(body["observations"]) is not dict or type(body["constraints"]) is not list:
            raise ValueError("reasoning_explicit_inputs_required")
        envelope=body["reasoning_request"]
        if type(envelope) is not dict or set(envelope) not in ({"schema","evidence_scope","output_schema","budget"},{"schema","evidence_scope","output_schema","budget","reuse_completed_candidate"}):
            raise ValueError("invalid_reasoning_envelope")
        completed_reuse=envelope.get("reuse_completed_candidate",False)
        if type(completed_reuse) is not bool:
            raise ValueError("invalid_completed_candidate_reuse")
        if envelope["schema"]!=SCHEMA or envelope["output_schema"]!=OUTPUT_SCHEMA:
            raise ValueError("unsupported_reasoning_schema")
        scope=envelope["evidence_scope"]
        if scope!={"project":"legacy-shared","sources":list(SOURCE_LANES)}:
            raise ValueError("unsupported_reasoning_evidence_scope")
        budget=envelope["budget"]
        if (type(budget) is not dict or set(budget)!=set(NATIVE_BUDGET)
                or any(type(v) is not int or v!=NATIVE_BUDGET[k] for k,v in budget.items())):
            raise ValueError("unsupported_reasoning_budget")
        config=os.environ if environ is None else environ
        # Use one captured credential revision for authorization and binding.
        config={TOKEN_HASH_ENV:config.get(TOKEN_HASH_ENV,"")}
        _authorize(headers,config)
        binding=grant_binding(config)
    if "domain_request" in inputs["observations"]:
        from services.fabric.msc_domain_reasoning import inspect
        from services.fabric.msc_native_domain_metadata import authorize
        inspect(inputs["observations"],explicit)
        domain_binding=authorize(inputs["observations"],headers,environ=environ)
    return inputs,{"schema":SCHEMA,"status":"validated","mode":"explicit_scoped_envelope" if explicit else "legacy_shared_compatibility",
                   "input_bytes":size,"budget":dict(NATIVE_BUDGET),"output_schema":OUTPUT_SCHEMA,
                   "evidence_scope":{"project":"legacy-shared","sources":list(SOURCE_LANES)},
                   "cache_grant_binding":binding,"domain_grant_binding":domain_binding,
                   "reuse_completed_candidate":completed_reuse,
                   "explicit_scope_grant_checked":explicit,"source_level_grants_verified":False,
                   "project_isolation_verified":False,"hard_runtime_budget_enforced":False,
                   "grants_authority":False,"external_execution_allowed":False}
