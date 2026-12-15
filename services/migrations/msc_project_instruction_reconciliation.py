"""GAP-002: compare owner-visible configuration digest claims, offline.

Restricted or hidden platform instructions are outside this utility's scope.
No extraction, execution, reconstruction, or installation of instruction text.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

SCHEMA = "MSC-PROJECT-INSTRUCTION-RECONCILIATION-1.0"
MANIFEST_SCHEMA = "MSC-OWNER-VISIBLE-INSTRUCTION-MANIFEST-1.0"
_SHA = re.compile(r"[0-9a-f]{64}")
_ALLOWED = frozenset({"OWNER_VISIBLE_PROJECT_INSTRUCTIONS", "OWNER_VISIBLE_PROJECT_CONFIGURATION"})


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip() or len(value) > 500:
        raise ValueError("GAP-002 invalid " + field)
    return value


def _manifest(value: Any, role: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "schema", "role", "project_id", "source_ref", "records"
    } or value["schema"] != MANIFEST_SCHEMA or value["role"] != role:
        raise ValueError("GAP-002 invalid owner-visible manifest")
    project_id = _text(value["project_id"], "project_id")
    source_ref = _text(value["source_ref"], "source_ref")
    if not isinstance(value["records"], list):
        raise ValueError("GAP-002 records must be a list")
    records = {}
    for record in value["records"]:
        if not isinstance(record, dict) or set(record) != {
            "kind", "content_sha256", "byte_length"
        }:
            raise ValueError("GAP-002 invalid record envelope")
        kind = record["kind"]
        if not isinstance(kind, str) or kind not in _ALLOWED or kind in records:
            raise ValueError("GAP-002 unsupported or duplicate owner-visible configuration kind")
        digest, length = record["content_sha256"], record["byte_length"]
        if digest is not None and (not isinstance(digest, str) or not _SHA.fullmatch(digest)):
            raise ValueError("GAP-002 invalid digest")
        if length is not None and (type(length) is not int or length < 0):
            raise ValueError("GAP-002 invalid byte length")
        records[kind] = {"content_sha256": digest, "byte_length": length}
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"), allow_nan=False)
    return {"project_id": project_id, "source_ref": source_ref,
            "manifest_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            "records": records}


def reconcile_project_instructions(*, audit_manifest: dict | None = None,
                                   owner_manifest: dict | None = None) -> dict[str, Any]:
    """Compare owner-visible claims for the same project and exact byte representation."""
    audit = _manifest(audit_manifest, "AUDIT_BASELINE") if audit_manifest is not None else None
    owner = _manifest(owner_manifest, "OWNER_VISIBLE_CAPTURE") if owner_manifest is not None else None
    if audit is not None and owner is not None and audit["project_id"] != owner["project_id"]:
        raise ValueError("GAP-002 mismatched project scope")
    rows = []
    for kind in sorted(_ALLOWED):
        a = audit["records"].get(kind) if audit else None
        b = owner["records"].get(kind) if owner else None
        if a is None or b is None:
            status = "UNKNOWN_MISSING_COMPARABLE_SOURCE"
        elif any(a[field] is not None and b[field] is not None and a[field] != b[field]
                 for field in ("content_sha256", "byte_length")):
            status = "SUPPLIED_CLAIMS_DIFFER"
        elif any(a[field] is None or b[field] is None for field in ("content_sha256", "byte_length")):
            status = "UNKNOWN_INCOMPLETE_CLAIMS"
        else:
            status = "SUPPLIED_CLAIMS_MATCH"
        rows.append({"kind": kind, "status": status,
                     "audit_claim_present": a is not None, "owner_claim_present": b is not None})
    return {
        "schema": SCHEMA, "transaction": 276, "gap_id": "GAP-002", "severity": "HIGH",
        "gap_status": "OPEN_CONFIGURATION_ACCESS_LIMITATION",
        "status": "BOUNDED_COMPARISON_COMPLETE_GAP_REMAINS_OPEN" if audit and owner
                  else "WAITING_FOR_COMPARABLE_OWNER_VISIBLE_MANIFESTS",
        "audit_manifest_sha256": audit["manifest_sha256"] if audit else None,
        "owner_manifest_sha256": owner["manifest_sha256"] if owner else None,
        "scope": "OWNER_VISIBLE_CONFIGURATION_DIGEST_CLAIMS_ONLY",
        "comparisons": rows,
        "source_bytes_verified": False, "source_authenticity_verified": False,
        "complete_instruction_inventory_verified": False,
        "hidden_or_platform_instruction_scope": "OUT_OF_SCOPE_NOT_RECOVERED",
        "behavioral_parity_verified": False, "configuration_parity_verified": False,
        "instruction_text_returned": False, "instruction_text_executed": False,
        "source_state_mutated": False, "destination_configuration_mutated": False,
    }
