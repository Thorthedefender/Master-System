"""GAP-003: compare missing-item references against owner-held backup claims.

Offline metadata only; no recovery, deletion inference or automatic ingest.
"""
from __future__ import annotations

import re
from typing import Any

MANIFEST_SCHEMA = "MSC-MISSING-SOURCE-BACKUP-MANIFEST-1.0"
SCHEMA = "MSC-MISSING-SOURCE-BACKUP-RECONCILIATION-1.0"
_SHA = re.compile(r"[0-9a-f]{64}")
_KINDS = frozenset({"CONVERSATION", "FILE"})


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip() or len(value) > 500:
        raise ValueError("GAP-003 invalid " + name)
    return value


def _manifest(value: Any, role: str) -> tuple[str, dict]:
    if not isinstance(value, dict) or set(value) != {
        "schema", "role", "project_id", "source_ref", "records"
    } or value["schema"] != MANIFEST_SCHEMA or value["role"] != role:
        raise ValueError("GAP-003 invalid manifest envelope")
    project = _text(value["project_id"], "project_id")
    _text(value["source_ref"], "source_ref")
    if not isinstance(value["records"], list):
        raise ValueError("GAP-003 records must be a list")
    records = {}
    for item in value["records"]:
        if not isinstance(item, dict) or set(item) != {
            "kind", "item_id", "content_sha256", "byte_length"
        }:
            raise ValueError("GAP-003 invalid record envelope")
        kind = item["kind"]
        if not isinstance(kind, str) or kind not in _KINDS:
            raise ValueError("GAP-003 invalid item kind")
        key = (kind, _text(item["item_id"], "item_id"))
        if key in records:
            raise ValueError("GAP-003 duplicate item reference")
        digest, size = item["content_sha256"], item["byte_length"]
        if digest is not None and (not isinstance(digest, str) or not _SHA.fullmatch(digest)):
            raise ValueError("GAP-003 invalid digest")
        if size is not None and (type(size) is not int or size < 0):
            raise ValueError("GAP-003 invalid byte length")
        records[key] = (digest, size)
    return project, records


def reconcile_missing_source_backups(*, missing_manifest: dict | None = None,
                                     backup_manifest: dict | None = None) -> dict[str, Any]:
    """Compare supplied claims; item IDs must be stable and byte representations comparable."""
    missing = _manifest(missing_manifest, "MISSING_REFERENCE_INVENTORY") if missing_manifest is not None else None
    backup = _manifest(backup_manifest, "OWNER_HELD_BACKUP") if backup_manifest is not None else None
    if missing is not None and backup is not None and missing[0] != backup[0]:
        raise ValueError("GAP-003 cross-project comparison forbidden")
    refs = missing[1] if missing is not None else {}
    copies = backup[1] if backup is not None else {}
    rows = []
    for key in sorted(refs.keys() | copies.keys()):
        left, right = refs.get(key), copies.get(key)
        if missing is None or backup is None:
            status = "UNKNOWN_MISSING_COMPARABLE_MANIFEST"
        elif left is None:
            status = "BACKUP_REFERENCE_NOT_IN_MISSING_INVENTORY"
        elif right is None:
            status = "UNKNOWN_NOT_LISTED_IN_SUPPLIED_BACKUP"
        elif any(a is not None and b is not None and a != b for a, b in zip(left, right)):
            status = "BACKUP_CLAIMS_CONFLICT"
        elif any(v is None for v in (*left, *right)):
            status = "UNKNOWN_INCOMPLETE_CLAIMS"
        else:
            status = "BACKUP_CANDIDATE_CLAIMS_MATCH"
        rows.append({"kind": key[0], "item_id": key[1], "status": status})
    return {
        "schema": SCHEMA,
        "gap_status": "OPEN_DELETED_SOURCE_RECOVERY_LIMITATION",
        "comparison_available": missing is not None and backup is not None,
        "comparisons": rows,
        "deleted_item_count": None,
        "unrecovered_item_count": None,
        "deletion_verified": False,
        "source_bytes_verified": False,
        "source_authenticity_verified": False,
        "recovery_verified": False,
        "inventory_completeness_verified": False,
    }
