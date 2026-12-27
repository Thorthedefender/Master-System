"""Offline PR37-385 review of explicitly supplied backup bytes.

No paths, archive extraction, backup/restore, authorization or live state.
The independently reviewed inventory and manifest digest are required.
"""
from __future__ import annotations

import hashlib
import json
import re

SCHEMA = "MSC-BACKUP-BYTE-REVIEW-1.0"
MAX_MANIFEST_BYTES = 65536
MAX_STORES = 128
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_MANIFEST_FIELDS = 2 + 3 * MAX_STORES
_NAME = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
_SHA = re.compile(r"[0-9a-f]{64}\Z")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_manifest_key")
        result[key] = value
    return result


def manifest_structure_within_budget(raw, *, depth_limit, field_limit):
    """Linear nonallocating structure scan before JSON decoding.

    Both review schemas contain only JSON objects, scalar values and strings.
    Ignore delimiters inside quoted/escaped strings; JSON decoding still
    validates grammar and duplicates. No actual payload is included in errors.
    """
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_MANIFEST_BYTES:
        return False
    depth = fields = 0
    quoted = escaped = False
    for byte in raw:
        if quoted:
            if escaped:
                escaped = False
            elif byte == 92:
                escaped = True
            elif byte == 34:
                quoted = False
        elif byte == 34:
            quoted = True
        elif byte == 123:
            depth += 1
            if depth > depth_limit:
                return False
        elif byte == 125:
            depth -= 1
            if depth < 0:
                return False
        elif byte == 58:
            fields += 1
            if fields > field_limit:
                return False
        elif byte in (91, 93):
            # Arrays are absent from both fixed object schemas.
            return False
    return depth == 0 and not quoted and not escaped


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def _held(reason):
    return {"schema": SCHEMA, "status": "held", "reason": reason,
            "bytes_verified": False, "restore_authorized": False,
            "restore_performed": False, "live_host_verified": False}


def review_backup_bytes(manifest, *, expected_manifest_sha256, required_stores, stores):
    """Compare a canonical manifest with independently pinned inventory and bytes.

    Bounded in-memory review only; no authenticity or restore acceptance claim.
    Failure responses omit names, payloads, digests and exception text.
    """
    if (type(required_stores) is not tuple or not 1 <= len(required_stores) <= MAX_STORES
            or any(type(name) is not str or not _NAME.fullmatch(name) for name in required_stores)
            or len(set(required_stores)) != len(required_stores)):
        return _held("invalid_required_inventory")
    if (type(manifest) is not bytes or not 1 <= len(manifest) <= MAX_MANIFEST_BYTES
            or type(expected_manifest_sha256) is not str
            or not _SHA.fullmatch(expected_manifest_sha256)):
        return _held("invalid_manifest_input")
    if _digest(manifest) != expected_manifest_sha256:
        return _held("manifest_pin_mismatch")
    if not manifest_structure_within_budget(manifest, depth_limit=3, field_limit=MAX_MANIFEST_FIELDS):
        return _held("manifest_structure_budget_exceeded")
    try:
        value = json.loads(manifest.decode("ascii"), object_pairs_hook=_unique)
        if (type(value) is not dict or set(value) != {"schema", "stores"}
                or value["schema"] != SCHEMA or type(value["stores"]) is not dict):
            return _held("invalid_manifest_schema")
        if json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii") != manifest:
            return _held("noncanonical_manifest")
        entries = value["stores"]
        if set(entries) != set(required_stores):
            return _held("manifest_inventory_mismatch")
        for entry in entries.values():
            if (type(entry) is not dict or set(entry) != {"sha256", "byte_length"}
                    or type(entry["sha256"]) is not str or not _SHA.fullmatch(entry["sha256"])
                    or type(entry["byte_length"]) is not int
                    or not 0 <= entry["byte_length"] <= MAX_TOTAL_BYTES):
                return _held("invalid_store_metadata")
    except (ValueError, TypeError, RecursionError, UnicodeError):
        return _held("invalid_manifest_encoding")
    if type(stores) is not dict or len(stores) != len(required_stores) or set(stores) != set(required_stores):
        return _held("supplied_inventory_mismatch")
    if any(type(data) is not bytes for data in stores.values()):
        return _held("invalid_store_bytes")
    if sum(map(len, stores.values())) > MAX_TOTAL_BYTES:
        return _held("review_byte_budget_exceeded")
    for name in required_stores:
        data, entry = stores[name], entries[name]
        if len(data) != entry["byte_length"] or _digest(data) != entry["sha256"]:
            return _held("store_integrity_mismatch")
    return {"schema": SCHEMA, "status": "verified_supplied_bytes",
            "checked_store_count": len(required_stores), "bytes_verified": True,
            "restore_authorized": False, "restore_performed": False,
            "live_host_verified": False, "authenticity_verified": False}
