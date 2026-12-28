"""PR37-061: lossless bounded structured compression of retained context.

No generated summary substitutes for source evidence. Canonical JSON is the
comparison ground truth; the digest is integrity, not source authentication.
"""
import base64
import binascii
import hashlib
import json
import zlib

from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-COGNITIVE-CONTEXT-COMPRESSION-1.0"
MAX_RAW=1024*1024
MAX_ENCODED=2*MAX_RAW
FIELDS=("goal","observations","constraints","memory_recall","world_context",
        "associative_reasoning","evidence","context_manifest","context_budget",
        "identity_grounding","relationship_grounding","contradiction_graph","uncertainty","risks","confidence")


def _reference(value):
    return type(value) is str and 0<len(value)<=256 and bool(value.strip())


def source_projection(cycle):
    try:
        if type(cycle) is not dict or type(cycle.get("runtime_context")) is not dict:
            raise ValueError
        if not _reference(cycle.get("cycle_id")) or not _reference(cycle["runtime_context"].get("run_id")):
            raise ValueError
        raw=canonical({"cycle_id":cycle["cycle_id"],"run_id":cycle["runtime_context"]["run_id"],
                       **{key:cycle[key] for key in FIELDS}})
    except (KeyError,TypeError,ValueError,UnicodeError,RecursionError,OverflowError):
        raise ValueError("compression_source_invalid") from None
    if len(raw)>MAX_RAW:
        raise ValueError("compression_source_budget")
    return json.loads(raw)


def compress_context(cycle):
    raw=canonical(source_projection(cycle))
    if len(raw)>MAX_RAW:
        raise ValueError("compression_source_budget")
    encoded=base64.b64encode(zlib.compress(raw,level=6)).decode("ascii")
    if len(encoded)>MAX_ENCODED:
        raise ValueError("compression_encoded_budget")
    return {"schema":SCHEMA,"codec":"zlib+base64+canonical-json",
            "source_bytes":len(raw),"encoded_bytes":len(encoded),
            "source_sha256":hashlib.sha256(raw).hexdigest(),"payload":encoded,
            "lossless":True,"source_authenticated":False,"grants_authority":False}


def verify_context(cycle,bundle):
    expected=canonical(source_projection(cycle))
    if len(expected)>MAX_RAW or type(bundle) is not dict or set(bundle)!={
        "schema","codec","source_bytes","encoded_bytes","source_sha256","payload",
        "lossless","source_authenticated","grants_authority"}:
        raise ValueError("compression_contract_invalid")
    payload=bundle["payload"]
    if (bundle["schema"]!=SCHEMA or bundle["codec"]!="zlib+base64+canonical-json"
        or bundle["lossless"] is not True or bundle["source_authenticated"] is not False
        or bundle["grants_authority"] is not False or type(payload) is not str
        or type(bundle["source_bytes"]) is not int or bundle["source_bytes"]!=len(expected)
        or type(bundle["encoded_bytes"]) is not int or bundle["encoded_bytes"]!=len(payload)
        or len(payload)>MAX_ENCODED):
        raise ValueError("compression_contract_invalid")
    try:
        packed=base64.b64decode(payload,validate=True)
        decoder=zlib.decompressobj()
        raw=decoder.decompress(packed,MAX_RAW+1)
        if len(raw)>MAX_RAW or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            raise ValueError("compression_stream_invalid")
    except (ValueError,binascii.Error,zlib.error,UnicodeError):
        raise ValueError("compression_stream_invalid") from None
    if raw!=expected or hashlib.sha256(raw).hexdigest()!=bundle["source_sha256"]:
        raise ValueError("compression_fidelity_violation")
    return json.loads(raw)


def preview_reference(record,cycle_id,lane):
    if lane not in ("memory","world") or type(record) is not dict or not _reference(cycle_id):
        raise ValueError("compression_preview_invalid")
    key="memory_id" if lane=="memory" else "entity_id"
    if not _reference(record.get(key)):
        raise ValueError("compression_preview_invalid")
    try:
        raw=canonical(record)
        if len(raw)>MAX_RAW:
            raise ValueError
    except (TypeError,ValueError,UnicodeError,RecursionError,OverflowError):
        raise ValueError("compression_preview_invalid") from None
    return {"cycle_id":cycle_id,"lane":lane,"reference":record[key],
            "source_projection_sha256":hashlib.sha256(raw).hexdigest(),
            "display_preview_only":True,"material_evidence_in_core_cycle":True,
            "source_authenticated":False}
