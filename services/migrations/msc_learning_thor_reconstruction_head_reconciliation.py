"""Transaction 320: compare supplied historical cursor claims without promoting them.

CAP-254's frozen native cursor and receipts are deliberately not changed here.
A source-version observation is not historical evidence or a new native head.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from typing import Any, Mapping

SCHEMA = "MSC-LT-HISTORICAL-HEAD-RECONCILIATION-1.0"
ERROR = "MSC-LT-REBASE-004"
ROOT = "/Learning Thor/Historical Reconstruction/"
POINTER_PATH = ROOT + "Historical Reconstruction Current Head.json"
CURRENT_PATH = ROOT + "Thor-Els Historical Reconstruction CURRENT.md"
MAX_BYTES = 8 * 1024 * 1024
_DATE = r"\d{4}-\d{2}-\d{2}"
_HEADING = re.compile(r"^#{1,6}[ \t]+(?:\d+\.[ \t]+)?Updated reconstruction cursor[ \t]*$", re.M | re.I)
_FIELDS = {
    "Historical reconstruction complete through": "complete_through",
    "Historical reconstruction visible through": "visible_through",
    "Next ingest date": "next_ingest",
}


def _fail(message: str) -> ValueError:
    return ValueError(ERROR + ": " + message)


def _text(raw: bytes) -> str:
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES:
        raise _fail("source bytes missing or outside size bound")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _fail("source must be UTF-8") from exc


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out = {}
    for key, value in pairs:
        if key in out:
            raise _fail("duplicate JSON field")
        out[key] = value
    return out


def _cursor(fields: Mapping[str, Any]) -> dict[str, Any]:
    if any(not isinstance(fields.get(k), str) for k in _FIELDS.values()):
        raise _fail("incomplete cursor declaration")
    complete, visible, next_ingest = (fields[k].strip() for k in _FIELDS.values())
    cm = re.fullmatch(rf"({_DATE}) EOD(?: \(supplied horizon ~\d{{2}}:\d{{2}}\))?", complete)
    vm = re.fullmatch(rf"({_DATE})(?: ~(\d{{2}}):(\d{{2}}))?(?: (PARTIAL|boundary|EOD))?", visible)
    nm = re.fullmatch(rf"({_DATE})(?: (continuation))?", next_ingest)
    if not (cm and vm and nm):
        raise _fail("unrecognized cursor syntax")
    try:
        cd, vd, nd = (date.fromisoformat(m[1]) for m in (cm, vm, nm))
    except ValueError as exc:
        raise _fail("invalid cursor date") from exc
    minute = None
    if vm[2] is not None:
        h, m = int(vm[2]), int(vm[3])
        if h > 23 or m > 59:
            raise _fail("invalid visible clock")
        minute = 60 * h + m
    label = vm[4] or "UNSPECIFIED"
    if cd > vd or nd < vd:
        raise _fail("contradictory cursor dates")
    if label == "PARTIAL" and (cd >= vd or nd != vd or nm[2] != "continuation"):
        raise _fail("partial cursor must retain its continuation")
    return {
        "complete_through": complete, "visible_through": visible,
        "next_ingest": next_ingest, "visible_status": label,
        "complete_date": cd.isoformat(), "visible_date": vd.isoformat(),
        "visible_approximate_minute": minute,
    }


def _pointer(raw: bytes) -> dict[str, Any]:
    try:
        obj = json.loads(_text(raw), object_pairs_hook=_unique_object)
    except json.JSONDecodeError as exc:
        raise _fail("malformed pointer JSON") from exc
    if not isinstance(obj, dict) or obj.get("artifact") != "Thor-Els Historical Reconstruction Current Head":
        raise _fail("unrecognized pointer identity")
    fields = obj.get("updated_through")
    if not isinstance(fields, dict):
        raise _fail("missing pointer cursor")
    return _cursor(fields)


def _current(raw: bytes) -> dict[str, Any]:
    document = _text(raw).replace("\r\n", "\n")
    headings = list(_HEADING.finditer(document))
    if not headings:
        raise _fail("no explicit updated reconstruction cursor")
    # The last explicit section is the declared cursor; an invalid final
    # section must not fall back to the introductory horizon or an older one.
    section = document[headings[-1].end():]
    block = re.match(r"\s*```text[ \t]*\n(.*?)\n```[ \t]*(?:\n|$)", section, re.S)
    if not block:
        raise _fail("missing final cursor block")
    fields = {}
    for line in block[1].splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() in _FIELDS:
            field = _FIELDS[key.strip()]
            if field in fields:
                raise _fail("duplicate final cursor field")
            fields[field] = value.strip()
    return _cursor(fields)


def _record(lock: Mapping[str, Any], path: str) -> Mapping[str, Any]:
    records = lock.get("records")
    if not isinstance(records, list):
        raise _fail("invalid supplied source inventory")
    matches = [r for r in records if isinstance(r, Mapping) and r.get("path") == path]
    if len(matches) != 1:
        raise _fail("source inventory must contain exactly one record for each path")
    return matches[0]


def _observe(raw: bytes | None, identity: Mapping[str, Any] | None,
             record: Mapping[str, Any], parser: Any) -> dict[str, Any]:
    if raw is None:
        return {"available": False, "cursor": None, "lock_identity_match": False,
                "lock_size_match": None, "lock_sha256_match": None, "sha256": None}
    if not isinstance(identity, Mapping) or identity.get("path") != record.get("path"):
        raise _fail("source identity or path missing/mismatched")
    if any(not isinstance(identity.get(k), str) or not identity[k] for k in ("file_id", "version_id")):
        raise _fail("source file and version identity required")
    cursor = parser(raw)
    digest = hashlib.sha256(raw).hexdigest()
    expected_hash = record.get("sha256")
    if expected_hash is not None and (not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_hash)):
        raise _fail("invalid supplied inventory digest")
    return {
        "available": True, "cursor": cursor, "sha256": digest,
        "lock_identity_match": all(identity.get(k) == record.get(k) for k in ("path", "file_id", "version_id")),
        "lock_size_match": len(raw) == record.get("size_bytes"),
        "lock_sha256_match": digest == expected_hash if expected_hash is not None else None,
    }


def _order(pointer: dict[str, Any] | None, current: dict[str, Any] | None) -> str:
    if pointer is None or current is None:
        return "UNKNOWN_MISSING_SOURCE"
    def cmp(a: Any, b: Any) -> int:
        return (a > b) - (a < b)
    complete = cmp(pointer["complete_date"], current["complete_date"])
    visible = cmp(pointer["visible_date"], current["visible_date"])
    if visible == 0:
        a, b = pointer["visible_approximate_minute"], current["visible_approximate_minute"]
        if a is None or b is None:
            if pointer["visible_through"] != current["visible_through"]:
                return "UNKNOWN_VISIBLE_ORDER"
        else:
            visible = cmp(a, b)
    if complete <= 0 and visible <= 0 and (complete or visible):
        return "POINTER_BEHIND_DECLARED_CURRENT_CURSOR"
    if complete >= 0 and visible >= 0 and (complete or visible):
        return "POINTER_AHEAD_CONFLICT"
    if complete or visible:
        return "CURSOR_ORDER_CONFLICT"
    if any(pointer[k] != current[k] for k in _FIELDS.values()):
        return "CURSOR_FIELDS_DIFFER"
    return "DECLARED_CURSOR_FIELDS_MATCH"


def assess_historical_reconstruction_head(*, inventory_lock: Mapping[str, Any],
        pointer_bytes: bytes | None = None, pointer_identity: Mapping[str, Any] | None = None,
        current_bytes: bytes | None = None, current_identity: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Offline observation only: no writes, resolver invocation or source promotion."""
    if not isinstance(inventory_lock, Mapping) or inventory_lock.get("source_project") != "Learning Thor":
        raise _fail("Learning Thor inventory required")
    pointer = _observe(pointer_bytes, pointer_identity, _record(inventory_lock, POINTER_PATH), _pointer)
    current = _observe(current_bytes, current_identity, _record(inventory_lock, CURRENT_PATH), _current)
    both = (pointer, current)
    if not all(x["available"] for x in both):
        status = "SOURCE_RECOVERY_PENDING"
    elif not all(x["lock_identity_match"] and x["lock_size_match"] for x in both):
        status = "SOURCE_VERSION_OR_SIZE_MISMATCH"
    elif any(x["lock_sha256_match"] is False for x in both):
        status = "SOURCE_DIGEST_MISMATCH"
    elif not all(x["lock_sha256_match"] is True for x in both):
        status = "LOCK_METADATA_MATCH_BYTE_IDENTITY_UNVERIFIED"
    else:
        status = "SUPPLIED_LOCK_BYTES_MATCH_REVIEW_REQUIRED"
    return {
        "schema": SCHEMA, "status": status, "pointer": pointer, "current": current,
        "observed_divergence": _order(pointer["cursor"], current["cursor"]),
        "scope": "DECLARED_HISTORICAL_CURSOR_COMPARISON_ONLY",
        "native_cursor_promotion_permitted": False, "selected_native_head": None,
        "source_parity_verified": False, "later_completeness_inferred": False,
        "historical_state_mutated": False, "live_state_mutated": False,
        "source_evidence_mutated": False, "owner_review_required": True,
    }
