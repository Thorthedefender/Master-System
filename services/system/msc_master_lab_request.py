"""PR37-043: strict Master-to-Lab request contract preview only.

No transport, persistence, Lab execution, result ingestion or approval.
All values are fixed synthetic scenario selectors or bounded integers.
"""
import hashlib
import hmac
import json
import os
import re

from services.system.msc_master_lab_registry import approved_descriptors, registry_revision

LAB_REQUEST_PATH = "/api/master/lab-request-preview"
SCHEMA = "MSC-MASTER-LAB-REQUEST-1.0"
TOKEN_HASH_ENV = "MSC_MASTER_LAB_PREVIEW_TOKEN_SHA256"
MAX_BYTES = 4096
_HEX = re.compile(r"[0-9a-f]{64}\Z")


def _unique(pairs):
    result = {}
    for key,value in pairs:
        if key in result:
            raise ValueError("duplicate_request_field")
        result[key]=value
    return result


def _constant(_):
    raise ValueError("invalid_request_constant")


def authorize_preview(header, *, environ=None):
    env = os.environ if environ is None else environ
    expected = env.get(TOKEN_HASH_ENV,"")
    if (type(expected) is not str or not _HEX.fullmatch(expected)
            or type(header) is not str or not header.startswith("Bearer ")
            or not 32 <= len(header[7:]) <= 512 or not header[7:].isascii()
            or any(ord(c)<33 or ord(c)>126 for c in header[7:])):
        raise PermissionError("lab_preview_denied")
    actual = hashlib.sha256(header[7:].encode("ascii")).hexdigest()
    if not hmac.compare_digest(actual,expected):
        raise PermissionError("lab_preview_denied")


def _object(value, keys):
    if type(value) is not dict or set(value)!=set(keys):
        raise ValueError("invalid_lab_request_fields")


def _integer(value, low, high):
    if type(value) is not int or not low<=value<=high:
        raise ValueError("invalid_lab_request_budget_or_data")
    return value


def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")


def preview_request(raw, header, *, environ=None):
    authorize_preview(header,environ=environ)
    return validate_request(raw,environ=environ)


def validate_request(raw, *, environ=None):
    """Pure contract validation; not an authorization or dispatch receipt."""
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_BYTES:
        raise ValueError("invalid_lab_request_size")
    try:
        body = json.loads(raw.decode("utf-8"),object_pairs_hook=_unique,parse_constant=_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError("invalid_lab_request_json") from None
    _object(body,("schema","capability_id","revision","registry_revision","scope","data","budget","expected_result"))
    if body["schema"]!=SCHEMA or type(body["capability_id"]) is not str:
        raise ValueError("invalid_lab_request_contract")
    approved=approved_descriptors(environ=environ)
    descriptor=approved.get(body["capability_id"])
    if descriptor is None:
        raise PermissionError("lab_capability_not_approved")
    if type(body["revision"]) is not int or body["revision"]!=descriptor.revision:
        raise ValueError("unsupported_lab_request_revision")
    revision=registry_revision(approved)
    if body["registry_revision"]!=revision:
        raise ValueError("lab_registry_revision_changed")
    scope=body["scope"]
    _object(scope,("environment","data_class","permissions"))
    if scope["environment"]!="lab" or scope["data_class"]!="synthetic_only" or scope["permissions"]!=["synthetic_parameters"]:
        raise ValueError("lab_scope_denied")
    data=body["data"]
    _object(data,descriptor.data_fields)
    if type(data["scenario"]) is not str or data["scenario"] not in descriptor.scenarios:
        raise ValueError("unapproved_lab_scenario")
    _integer(data["seed"],0,2**32-1)
    cases=_integer(data["cases"],1,descriptor.max_cases)
    budget=body["budget"]
    _object(budget,("cases","steps","seconds"))
    if _integer(budget["cases"],1,descriptor.max_cases)!=cases:
        raise ValueError("lab_case_budget_mismatch")
    _integer(budget["steps"],cases,descriptor.max_steps)
    _integer(budget["seconds"],1,descriptor.max_seconds)
    expected=body["expected_result"]
    _object(expected,("kind","revision","review_only"))
    if (expected["kind"]!=descriptor.result_kind or type(expected["revision"]) is not int
            or expected["revision"]!=1 or expected["review_only"] is not True):
        raise ValueError("unsupported_lab_result_contract")
    digest=hashlib.sha256(_canonical(body)).hexdigest()
    return {"schema":"MSC-MASTER-LAB-REQUEST-PREVIEW-1.0",
            "status":"validated_preview_runtime_unavailable","request":body,
            "request_digest":{"algorithm":"sha256","digest":digest,"authenticity_verified":False},
            "budget_enforced_at_execution":False,"review_required":True,
            "runtime_available":False,"dispatch_performed":False,"persisted":False,
            "sandbox_control_allowed":False,"production_write_allowed":False,
            "grants_authority":False}


def request_http(handler, query):
    # Auth before reading input, no transfer coding or ambiguous lengths.
    try:
        headers=handler.headers.get_all("Authorization",[])
        if len(headers)!=1:
            raise PermissionError("lab_preview_denied")
        authorize_preview(headers[0])
        lengths=handler.headers.get_all("Content-Length",[])
        content_types=handler.headers.get_all("Content-Type",[])
        if (query or handler.headers.get_all("Transfer-Encoding",[]) or
                handler.headers.get_all("Content-Encoding",[]) or len(content_types)!=1 or len(lengths)!=1
                or not re.fullmatch(r"[0-9]{1,5}",lengths[0])
                or not 1<=int(lengths[0])<=MAX_BYTES
                or handler.headers.get_content_type()!="application/json"):
            raise ValueError("invalid_lab_request_framing")
        size=int(lengths[0])
        raw=handler.rfile.read(size)
        if len(raw)!=size:
            raise ValueError("incomplete_lab_request")
        return handler.json(200,preview_request(raw,headers[0]))
    except PermissionError:
        handler.close_connection=True
        return handler.json(403,{"ok":False,"error":"lab_preview_denied"})
    except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
        handler.close_connection=True
        return handler.json(400,{"ok":False,"error":"invalid_lab_request"})
