"""PR37-027: versioned wire contracts for the native cognitive HTTP lane.

The catalog is deliberately partial. Explicit v1 requests are checked before
dispatch; legacy unversioned coercion stays compatible. Response validation
is used by regression fixtures, never as a post-commit rollback claim.
"""
from dataclasses import asdict, dataclass
from types import MappingProxyType
import math

from services.system.msc_master_capabilities import REGISTRY
from services.system.msc_master_ownership import ENTRYPOINTS

SCHEMA = "MSC-COMPONENT-CONTRACT-CATALOG-1.0"
CATALOG_PATH = "/api/master/component-contracts"


@dataclass(frozen=True, slots=True)
class Field:
    path: str
    kind: str
    required: bool = True


@dataclass(frozen=True, slots=True)
class Contract:
    capability: str
    revision: int
    request: tuple
    response: tuple
    errors: tuple


_COMMON_REQUEST = (Field("contract_revision","integer"), Field("capability_id","text",False),
                   Field("adapter_revision","text",False))
_COMMON_RESPONSE = (Field("ok","true"), Field("compatibility.contract_revision","integer"),
                    Field("compatibility.grants_authority","false"))
_ERRORS = ((400,"invalid_brain_request"), (409,"incompatible_contract"),
           (409,"write_ownership_conflict"), (500,"brain_runtime_error"),
           (503,"boot_write_unavailable"))
CONTRACTS = MappingProxyType({c.capability:c for c in (
    Contract("brain.cycle",1,_COMMON_REQUEST+(Field("goal","text"),
        Field("observations","object",False),Field("constraints","text_list",False),
        Field("reasoning_request","object",False)),
        _COMMON_RESPONSE+(Field("cycle.cycle_id","text"),Field("cycle.goal","text"),
        Field("cycle.runtime_context","object"),Field("cycle.evidence","object"),
        Field("cycle.candidate_plan","text_list"),Field("cycle.confidence","number"),
        Field("cycle.action.status","candidate_only"),Field("cycle.action.may_execute","false"),
        Field("cycle.action.requires_human_approval","true"),
        Field("cycle.action.external_execution_performed","false"),
        Field("cycle.causal_order.sequence","integer")), _ERRORS),
    Contract("brain.feedback",1,_COMMON_REQUEST+(Field("cycle_id","text"),Field("outcome","text"),
        Field("score","number",False),Field("notes","string",False)),
        _COMMON_RESPONSE+(Field("feedback_id","text"),Field("cycle_id","text"),
        Field("score","number"),Field("runtime_context","object"),
        Field("causal_order.sequence","integer"),Field("causal_order.parent_cycle_id","text")), _ERRORS),
)})


def _matches(kind,value):
    if kind=="text": return type(value) is str and bool(value.strip())
    if kind=="string": return type(value) is str
    if kind=="integer": return type(value) is int
    if kind=="number":
        try:
            return type(value) in (int,float) and math.isfinite(value)
        except OverflowError:
            return False
    if kind=="object": return type(value) is dict
    if kind=="text_list": return type(value) is list and all(type(v) is str for v in value)
    if kind=="true": return value is True
    if kind=="false": return value is False
    if kind=="candidate_only": return value=="candidate_only"
    return False


def _check(fields, payload):
    if type(payload) is not dict:
        raise ValueError("contract_object_required")
    for field in fields:
        value = payload
        for key in field.path.split("."):
            if type(value) is not dict or key not in value:
                if field.required:
                    raise ValueError("contract_missing_field:"+field.path)
                break
            value = value[key]
        else:
            if not _matches(field.kind,value):
                raise ValueError("contract_invalid_field:"+field.path)


def validate_explicit_request(capability,body):
    if "contract_revision" not in body:
        return
    contract = CONTRACTS[capability]
    if type(body["contract_revision"]) is not int or body["contract_revision"] != contract.revision:
        raise ValueError("contract_revision_mismatch")
    if set(body)-{f.path for f in contract.request}:
        raise ValueError("contract_unknown_field")
    _check(contract.request,body)


def validate_success(capability,payload):
    contract = CONTRACTS[capability]
    _check(contract.response,payload)
    if payload["compatibility"]["contract_revision"] != contract.revision:
        raise ValueError("response_contract_revision_mismatch")


def contract_report(entrypoint):
    if entrypoint not in ENTRYPOINTS:
        raise ValueError("unknown_master_entrypoint")
    rows = []
    for contract in CONTRACTS.values():
        item = REGISTRY.by_id[contract.capability]
        if item.revision != contract.revision:
            raise RuntimeError("contract_catalog_revision_drift")
        rows.append({"capability_id":contract.capability,"revision":contract.revision,
                     "method":item.method,"route":item.route,
                     "wired_in_profile":ENTRYPOINTS.index(entrypoint)>=item.minimum_layer,
                     "request":[asdict(f) for f in contract.request],
                     "success":[asdict(f) for f in contract.response],
                     "errors":[{"status":code,"error":error} for code,error in contract.errors],
                     "legacy_unversioned_supported":True})
    return {"schema":SCHEMA,"entrypoint":entrypoint,"items":rows,
            "version_policy":"breaking changes require a new revision; explicit unsupported revisions reject",
            "complete_project_catalog":False,"grants_authority":False}
