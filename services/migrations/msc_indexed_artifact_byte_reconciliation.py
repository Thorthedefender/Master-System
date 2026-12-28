"""GAP-006: reconcile authorized, caller-supplied artifact bytes and indexed text.

No file access, connector calls, document extraction or automatic ingest.
Hashes describe supplied inputs, not independently authenticated originals.
"""
from __future__ import annotations

import hashlib
from typing import Any

SCHEMA = "MSC-INDEXED-ARTIFACT-BYTE-RECONCILIATION-1.0"
CAPTURE_SCHEMA = "MSC-ARTIFACT-COMPARISON-CAPTURE-1.0"
MAX_CAPTURE_BYTES = 16 * 1024 * 1024
_ENCODINGS = frozenset({"utf-8", "utf-8-sig", "utf-16-le", "utf-16-be", "ascii", "latin-1"})
_COMMON = {"schema", "role", "project_id", "source_namespace",
           "logical_source_id", "version_ref", "source_ref"}


def _text(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value.strip() or value != value.strip()
            or len(value) > 1000 or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError("GAP-006 invalid " + field)
    return value


def _capture(value: Any, role: str, fields: set[str]) -> dict[str, Any]:
    if (not isinstance(value, dict) or set(value) != _COMMON | fields
            or value["schema"] != CAPTURE_SCHEMA or value["role"] != role):
        raise ValueError("GAP-006 invalid capture envelope")
    out = {k: _text(value[k], k) for k in
           ("project_id", "source_namespace", "logical_source_id", "source_ref")}
    version = value["version_ref"]
    out["version_ref"] = None if version is None else _text(version, "version_ref")
    return out


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _indexed(value: dict) -> tuple[dict, str]:
    out = _capture(value, "INDEXED_TEXT", {"text", "text_scope"})
    text, scope = value["text"], value["text_scope"]
    if not isinstance(scope, str) or scope not in {"FULL_TEXT_CLAIM", "EXCERPT"}:
        raise ValueError("GAP-006 invalid indexed text scope")
    if not isinstance(text, str) or (scope == "EXCERPT" and not text):
        raise ValueError("GAP-006 invalid indexed text")
    if len(text) > MAX_CAPTURE_BYTES:
        raise ValueError("GAP-006 indexed capture exceeds size bound")
    try:
        encoded = text.encode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise ValueError("GAP-006 invalid indexed Unicode text") from exc
    if len(encoded) > MAX_CAPTURE_BYTES:
        raise ValueError("GAP-006 indexed capture exceeds size bound")
    out.update(text_scope=scope, supplied_indexed_utf8_sha256=_sha(encoded),
               supplied_indexed_utf8_byte_length=len(encoded))
    return out, text


def _raw(value: dict) -> tuple[dict, bytes]:
    out = _capture(value, "RAW_ARTIFACT", {"raw_bytes", "format_claim", "encoding_claim"})
    payload, fmt, encoding = value["raw_bytes"], value["format_claim"], value["encoding_claim"]
    if type(payload) is not bytes or len(payload) > MAX_CAPTURE_BYTES:
        raise ValueError("GAP-006 raw capture must be bounded bytes")
    if not isinstance(fmt, str) or fmt not in {"PLAIN_TEXT", "OTHER_OR_UNKNOWN"}:
        raise ValueError("GAP-006 invalid format claim")
    if encoding is not None and (not isinstance(encoding, str) or encoding not in _ENCODINGS):
        raise ValueError("GAP-006 unsupported encoding claim")
    if fmt != "PLAIN_TEXT" and encoding is not None:
        raise ValueError("GAP-006 encoding claim requires plain text format")
    out.update(format_claim=fmt, encoding_claim=encoding,
               supplied_raw_sha256=_sha(payload), supplied_raw_byte_length=len(payload))
    return out, payload


def reconcile_indexed_artifact(*, indexed_capture: dict | None = None,
                               raw_capture: dict | None = None) -> dict[str, Any]:
    """Hash supplied bytes and compare exact decoded text only when eligible.

    Callers must establish source-native access authorization, identities,
    capture scope and provenance before supplying data. These claims are not
    independently verified by this utility. No normalization or fuzzy match.
    """
    index, indexed_text = _indexed(indexed_capture) if indexed_capture is not None else (None, None)
    raw, raw_bytes = _raw(raw_capture) if raw_capture is not None else (None, None)
    decoded_digest = None
    if index is None or raw is None:
        status = "UNKNOWN_MISSING_COMPARABLE_CAPTURE"
    elif any(index[k] != raw[k] for k in ("project_id", "source_namespace", "logical_source_id")):
        raise ValueError("GAP-006 cross-source comparison forbidden")
    elif index["version_ref"] is None or raw["version_ref"] is None:
        status = "UNKNOWN_SOURCE_VERSION"
    elif index["version_ref"] != raw["version_ref"]:
        status = "SOURCE_VERSION_CLAIMS_DIFFER"
    elif raw["format_claim"] != "PLAIN_TEXT":
        status = "UNSUPPORTED_OR_UNKNOWN_FORMAT"
    elif raw["encoding_claim"] is None:
        status = "UNKNOWN_TEXT_ENCODING"
    else:
        try:
            decoded = raw_bytes.decode(raw["encoding_claim"], errors="strict")
            decoded_digest = _sha(decoded.encode("utf-8", errors="strict"))
        except UnicodeError:
            status = "STRICT_TEXT_DECODING_FAILED"
        else:
            if index["text_scope"] == "EXCERPT":
                status = ("EXCERPT_FOUND_IN_DECODED_TEXT" if indexed_text in decoded
                          else "EXCERPT_NOT_FOUND_IN_DECODED_TEXT")
            else:
                status = ("SUPPLIED_FULL_TEXT_CLAIMS_MATCH" if indexed_text == decoded
                          else "SUPPLIED_FULL_TEXT_CLAIMS_DIFFER")
    return {
        "schema": SCHEMA,
        "gap_status": "OPEN_INDEXED_ARTIFACT_BYTE_LIMITATION",
        "indexed_capture": index,
        "raw_capture": raw,
        "decoded_text_utf8_sha256": decoded_digest,
        "comparison_status": status,
        "supplied_raw_bytes_hashed": raw is not None,
        "source_identity_verified": False,
        "source_version_verified": False,
        "source_authenticity_verified": False,
        "original_byte_identity_verified": False,
        "original_metadata_verified": False,
        "original_encoding_verified": False,
        "indexed_text_completeness_verified": False,
        "byte_archival_parity_verified": False,
        "native_ingest_performed": False,
    }
