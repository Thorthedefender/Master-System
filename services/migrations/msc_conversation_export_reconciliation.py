"""GAP-001: offline, owner-supplied conversation manifest comparison.

No account access, enumeration, download, evidence ingestion or project mutation.
A matching pair of manifests is not proof of exhaustive raw-chat coverage.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from typing import Any

SCHEMA = "MSC-CONVERSATION-EXPORT-RECONCILIATION-1.0"
MANIFEST_SCHEMA = "MSC-CONVERSATION-COMPARISON-MANIFEST-1.0"
_SHA = re.compile(r"[0-9a-f]{64}")


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True,
        ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def _identifier(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip() or len(value) > 500:
        raise ValueError("GAP-001 invalid " + name)
    return value


def _timestamp(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("GAP-001 invalid timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("GAP-001 invalid timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("GAP-001 timestamp requires offset")
    return parsed.isoformat()


def _manifest(value: Any, expected_role: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "schema", "role", "project_id", "source_ref", "source_sha256", "records"
    } or value["schema"] != MANIFEST_SCHEMA or value["role"] != expected_role:
        raise ValueError("GAP-001 invalid manifest envelope")
    project = _identifier(value["project_id"], "project_id")
    ref = _identifier(value["source_ref"], "source_ref")
    digest = value["source_sha256"]
    if not isinstance(digest, str) or not _SHA.fullmatch(digest):
        raise ValueError("GAP-001 source_sha256 must be lowercase SHA-256")
    if not isinstance(value["records"], list):
        raise ValueError("GAP-001 records must be a list")
    records = {}
    for row in value["records"]:
        if not isinstance(row, dict) or set(row) != {
            "conversation_id", "title", "created_at", "updated_at", "content_sha256"
        }:
            raise ValueError("GAP-001 invalid conversation record")
        key = _identifier(row["conversation_id"], "conversation_id")
        if key in records:
            raise ValueError("GAP-001 duplicate conversation ID")
        title, content = row["title"], row["content_sha256"]
        if title is not None and not isinstance(title, str):
            raise ValueError("GAP-001 title must be text or null")
        if content is not None and (not isinstance(content, str) or not _SHA.fullmatch(content)):
            raise ValueError("GAP-001 invalid content SHA-256")
        records[key] = {"title": title, "created_at": _timestamp(row["created_at"]),
                        "updated_at": _timestamp(row["updated_at"]), "content_sha256": content}
    return {"project_id": project, "source_ref": ref, "source_sha256": digest,
            "manifest_sha256": _hash(value), "records": records}


def reconcile_conversation_exports(*, audit_manifest: dict | None = None,
                                   export_manifest: dict | None = None) -> dict[str, Any]:
    """Compare only stable supplied IDs and comparable field claims.

    Callers must supply digests computed over the same exact representation.
    No raw bytes are accepted or independently checked by this helper.
    """
    audit = _manifest(audit_manifest, "AUDIT_BASELINE") if audit_manifest is not None else None
    export = _manifest(export_manifest, "OWNER_SUPPLIED_EXPORT") if export_manifest is not None else None
    result = {
        "schema": SCHEMA, "gap_id": "GAP-001", "transaction": 275,
        "severity": "CRITICAL_FORENSIC_COVERAGE",
        "gap_status": "OPEN_SOURCE_ACCESS_BLOCKER",
        "raw_project_conversation_total": None, "raw_project_coverage_percent": None,
        "exhaustive_raw_chat_coverage_verified": False,
        "source_bytes_verified": False, "official_export_authenticity_verified": False,
        "project_membership_independently_verified": False,
        "source_evidence_created": False, "source_state_mutated": False,
        "comparison_scope": "SUPPLIED_MANIFESTS_ONLY",
        "audit_manifest": {k:v for k,v in audit.items() if k != "records"} if audit else None,
        "export_manifest": {k:v for k,v in export.items() if k != "records"} if export else None,
        "audit_supplied_count": len(audit["records"]) if audit else None,
        "export_supplied_count": len(export["records"]) if export else None,
        "comparison": None,
    }
    if audit is None or export is None:
        result["status"] = "WAITING_FOR_COMPARABLE_OWNER_SUPPLIED_MANIFESTS"
        return result
    if audit["project_id"] != export["project_id"]:
        raise ValueError("GAP-001 mismatched project scope")
    left, right = audit["records"], export["records"]
    common = sorted(left.keys() & right.keys())
    rows = []
    for key in common:
        differences, unknown, matching = [], [], []
        for field in ("title", "created_at", "updated_at", "content_sha256"):
            a, b = left[key][field], right[key][field]
            if a is None or b is None:
                unknown.append(field)
            elif a == b:
                matching.append(field)
            else:
                differences.append(field)
        rows.append({"conversation_id": key, "different_fields": differences,
                     "unknown_fields": unknown, "matching_fields": matching})
    result["status"] = "BOUNDED_COMPARISON_COMPLETE_GAP_REMAINS_OPEN"
    result["comparison"] = {
        "audit_only_ids": sorted(left.keys() - right.keys()),
        "export_only_ids": sorted(right.keys() - left.keys()),
        "shared_ids": common, "shared_field_comparison": rows,
        "all_supplied_rows_match": bool(common) and set(left) == set(right)
            and all(not r["different_fields"] and not r["unknown_fields"] for r in rows),
        "missing_id_means_deleted": False, "matching_hash_claims_prove_raw_bytes": False,
    }
    return result
