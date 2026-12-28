"""PR37-044: inspect synthetic Lab result claims, never execute or apply them.

No live Lab exists. A request digest binds content, not an issued dispatch;
a reviewer bearer authenticates access to this preview, not the Lab producer.
"""
import hashlib
import hmac
import json
import os
import re

from services.system.msc_master_lab_request import validate_request, _canonical, _unique, _constant, _object, _integer

LAB_RESULT_PATH = "/api/master/lab-result-review-preview"
SCHEMA = "MSC-MASTER-LAB-RESULT-1.0"
TOKEN_HASH_ENV = "MSC_MASTER_LAB_RESULT_REVIEW_TOKEN_SHA256"
MAX_BYTES = 8192
_HEX = re.compile(r"[0-9a-f]{64}\Z")


def authorize_review(header, *, environ=None):
    env = os.environ if environ is None else environ
    expected = env.get(TOKEN_HASH_ENV,"")
    if (type(expected) is not str or not _HEX.fullmatch(expected)
            or type(header) is not str or not header.startswith("Bearer ")
            or not 32 <= len(header[7:]) <= 512 or not header[7:].isascii()
            or any(ord(c)<33 or ord(c)>126 for c in header[7:])):
        raise PermissionError("lab_result_review_denied")
    if not hmac.compare_digest(hashlib.sha256(header[7:].encode("ascii")).hexdigest(),expected):
        raise PermissionError("lab_result_review_denied")


def digest(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


def preview_result(raw, header, *, environ=None):
    authorize_review(header,environ=environ)
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_BYTES:
        raise ValueError("invalid_lab_result_size")
    try:
        body=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique,parse_constant=_constant)
        _object(body,("schema","request","request_digest","result","result_digest"))
        if body["schema"]!=SCHEMA:
            raise ValueError()
        request=validate_request(_canonical(body["request"]),environ=environ)
        rd=request["request_digest"]["digest"]
        if type(body["request_digest"]) is not str or not hmac.compare_digest(body["request_digest"],rd):
            raise ValueError()
        result=body["result"]
        _object(result,("kind","revision","provenance","outcomes","usage"))
        expected=body["request"]["expected_result"]
        if result["kind"]!=expected["kind"] or type(result["revision"]) is not int or result["revision"]!=expected["revision"]:
            raise ValueError()
        provenance=result["provenance"]
        _object(provenance,("source","request_digest","environment"))
        if provenance!={"source":"synthetic_fixture","request_digest":rd,"environment":"lab"}:
            raise ValueError()
        counts=result["outcomes"]
        _object(counts,("passed","failed","inconclusive"))
        budget=body["request"]["budget"]
        for key in counts:
            _integer(counts[key],0,budget["cases"])
        if sum(counts.values())!=budget["cases"]:
            raise ValueError()
        usage=result["usage"]
        _object(usage,("cases","steps","seconds"))
        if _integer(usage["cases"],1,budget["cases"])!=sum(counts.values()):
            raise ValueError()
        _integer(usage["steps"],usage["cases"],budget["steps"])
        _integer(usage["seconds"],0,budget["seconds"])
        # Bind both result and request even if the result's source is fabricated.
        expected_digest=digest({"request_digest":rd,"result":result})
        if type(body["result_digest"]) is not str or not hmac.compare_digest(body["result_digest"],expected_digest):
            raise ValueError()
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError,OverflowError):
        raise ValueError("invalid_lab_result") from None
    return {"schema":"MSC-MASTER-LAB-RESULT-REVIEW-1.0","status":"synthetic_claim_review_only",
            "request_digest":rd,"result_digest":expected_digest,
            "capability_id":body["request"]["capability_id"],"outcomes":dict(counts),
            "reported_usage":dict(usage),"integrity_matches":True,
            "provenance_claim":"synthetic_fixture","producer_authenticated":False,
            "dispatch_receipt_verified":False,"execution_verified":False,"budget_execution_verified":False,
            "review_required":True,"approved":False,"promotion_allowed":False,
            "code_applied":False,"configuration_changed":False,"persisted":False,
            "runtime_available":False,"grants_authority":False}


def result_http(handler, query):
    try:
        headers=handler.headers.get_all("Authorization",[])
        if len(headers)!=1:
            raise PermissionError()
        authorize_review(headers[0])
        lengths=handler.headers.get_all("Content-Length",[])
        content_types=handler.headers.get_all("Content-Type",[])
        if (query or handler.headers.get_all("Transfer-Encoding",[]) or
                handler.headers.get_all("Content-Encoding",[]) or len(content_types)!=1 or len(lengths)!=1
                or not re.fullmatch(r"[0-9]{1,5}",lengths[0])
                or not 1<=int(lengths[0])<=MAX_BYTES
                or handler.headers.get_content_type()!="application/json"):
            raise ValueError()
        size=int(lengths[0])
        raw=handler.rfile.read(size)
        if len(raw)!=size:
            raise ValueError()
        return handler.json(200,preview_result(raw,headers[0]))
    except PermissionError:
        handler.close_connection=True
        return handler.json(403,{"ok":False,"error":"lab_result_review_denied"})
    except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
        handler.close_connection=True
        return handler.json(400,{"ok":False,"error":"invalid_lab_result"})
