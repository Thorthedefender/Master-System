"""GAP-004: compare surviving Library and Project inventory metadata offline.

The historic 494-entry count is reported by the audit, not a completeness
denominator. Neither inventory proves all historical Project content.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

SCHEMA = "MSC-LIBRARY-SNAPSHOT-RECONCILIATION-1.0"
MANIFEST_SCHEMA = "MSC-LIBRARY-PROJECT-INVENTORY-1.0"
AUDIT_REPORTED_LIBRARY_ENTRY_COUNT = 494
_SHA = re.compile(r"[0-9a-f]{64}")


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip() or len(value) > 500:
        raise ValueError("GAP-004 invalid " + name)
    return value


def _manifest(value: Any, role: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "schema", "role", "project_id", "identity_namespace", "source_ref", "records"
    } or value["schema"] != MANIFEST_SCHEMA or value["role"] != role:
        raise ValueError("GAP-004 invalid inventory envelope")
    project = _text(value["project_id"], "project_id")
    namespace = _text(value["identity_namespace"], "identity_namespace")
    source = _text(value["source_ref"], "source_ref")
    if not isinstance(value["records"], list):
        raise ValueError("GAP-004 records must be a list")
    records = {}
    for row in value["records"]:
        if not isinstance(row, dict) or set(row) != {
            "item_id", "content_sha256", "byte_length"
        }:
            raise ValueError("GAP-004 invalid record envelope")
        key = _text(row["item_id"], "item_id")
        if key in records:
            raise ValueError("GAP-004 duplicate item identity")
        digest, length = row["content_sha256"], row["byte_length"]
        if digest is not None and (not isinstance(digest, str) or not _SHA.fullmatch(digest)):
            raise ValueError("GAP-004 invalid digest")
        if length is not None and (type(length) is not int or length < 0):
            raise ValueError("GAP-004 invalid byte length")
        records[key] = (digest, length)
    canonical = dict(value, records=sorted(value["records"], key=lambda x: x["item_id"]))
    data = json.dumps(canonical, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False)
    return {"project_id": project, "identity_namespace": namespace,
            "source_ref": source, "records": records,
            "manifest_claim_sha256": hashlib.sha256(data.encode("utf-8")).hexdigest()}


def reconcile_library_snapshot(*, library_manifest: dict | None = None,
                               project_manifest: dict | None = None) -> dict[str, Any]:
    """Compare claims only, using owner-established common stable item identities.

    The caller must establish Project scope and a shared identity mapping
    independently. Never infer identity from filenames or equal digests.
    """
    library = _manifest(library_manifest, "HISTORICAL_LIBRARY_SNAPSHOT") if library_manifest is not None else None
    project = _manifest(project_manifest, "PROJECT_ATTACHMENT_EXPORT") if project_manifest is not None else None
    if library is not None and project is not None:
        if library["project_id"] != project["project_id"]:
            raise ValueError("GAP-004 cross-project comparison forbidden")
        if library["identity_namespace"] != project["identity_namespace"]:
            raise ValueError("GAP-004 incomparable identity namespaces")
    left = library["records"] if library is not None else {}
    right = project["records"] if project is not None else {}
    rows = []
    for key in sorted(left.keys() | right.keys()):
        a, b = left.get(key), right.get(key)
        if library is None or project is None:
            status = "UNKNOWN_MISSING_COMPARABLE_INVENTORY"
        elif a is None:
            status = "ONLY_IN_SUPPLIED_PROJECT_INVENTORY"
        elif b is None:
            status = "ONLY_IN_SUPPLIED_LIBRARY_SNAPSHOT"
        elif any(x is not None and y is not None and x != y for x, y in zip(a, b)):
            status = "SUPPLIED_CONTENT_CLAIMS_CONFLICT"
        elif any(v is None for v in (*a, *b)):
            status = "UNKNOWN_INCOMPLETE_CONTENT_CLAIMS"
        else:
            status = "SUPPLIED_CONTENT_CLAIMS_MATCH"
        rows.append({"item_id": key, "status": status})
    def describe(manifest):
        if manifest is None:
            return None
        return {k: manifest[k] for k in ("project_id", "identity_namespace",
                                         "source_ref", "manifest_claim_sha256")} | {
            "supplied_unique_item_count": len(manifest["records"])
        }

    return {
        "schema": SCHEMA,
        "gap_status": "OPEN_HISTORICAL_LIBRARY_COVERAGE_LIMITATION",
        "audit_reported_library_entry_count": AUDIT_REPORTED_LIBRARY_ENTRY_COUNT,
        "audit_reported_count_verified": False,
        "library_inventory": describe(library),
        "project_inventory": describe(project),
        "comparison_available": library is not None and project is not None,
        "comparisons": rows,
        "historical_project_item_count": None,
        "historical_coverage_percentage": None,
        "historical_coverage_verified": False,
        "project_inventory_completeness_verified": False,
        "identity_mapping_verified": False,
        "source_bytes_verified": False,
        "source_authenticity_verified": False,
        "deletion_verified": False,
        "newness_verified": False,
    }
