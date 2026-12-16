"""GAP-020: preserve owner-supplied historical branch recovery claims.

No account access, definition reconstruction, current-head selection, runtime
registration, or reactivation. An artifact reference is not verified bytes.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

MANIFEST_SCHEMA = "MSC-ABANDONED-BRANCH-RECOVERY-MANIFEST-1.0"
SCHEMA = "MSC-ABANDONED-BRANCH-RECOVERY-REGISTER-1.0"
_SHA = re.compile(r"[0-9a-f]{64}")
_MAX_CLAIMS = 10000
_KINDS = {"EXPERIMENT", "ARCHITECTURE_BRANCH", "UNKNOWN"}
_LIFECYCLES = {"EXPERIMENTAL", "ACTIVE", "ABANDONED", "SUPERSEDED"}
_CLAIM_TYPES = {"EXISTENCE_REFERENCE", "ARTIFACT_REFERENCE",
                "LIFECYCLE_DECLARATION", "PARENT_REFERENCE"}


def _label(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 500
            or value != value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError("GAP-020 invalid " + field)
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise ValueError("GAP-020 invalid " + field)
    return value


def _claim(row: Any) -> dict:
    if not isinstance(row, dict) or set(row) != {
        "claim_id", "family_id", "branch_id", "branch_kind", "claim_type",
        "source_ref", "source_sha256", "value"
    }:
        raise ValueError("GAP-020 invalid claim envelope")
    result = {key: _label(row[key], key) for key in
              ("claim_id", "family_id", "branch_id", "source_ref")}
    kind, claim_type = row["branch_kind"], row["claim_type"]
    if not isinstance(kind, str) or kind not in _KINDS:
        raise ValueError("GAP-020 invalid branch kind")
    if not isinstance(claim_type, str) or claim_type not in _CLAIM_TYPES:
        raise ValueError("GAP-020 invalid claim type")
    value = row["value"]
    if claim_type == "EXISTENCE_REFERENCE":
        if value is not None:
            raise ValueError("GAP-020 existence reference must not carry a definition")
    elif claim_type == "ARTIFACT_REFERENCE":
        if not isinstance(value, dict) or set(value) != {"artifact_ref", "artifact_sha256"}:
            raise ValueError("GAP-020 invalid artifact reference")
        digest = value["artifact_sha256"]
        value = {"artifact_ref": _label(value["artifact_ref"], "artifact_ref"),
                 "artifact_sha256": _digest(digest, "artifact_sha256") if digest is not None else None}
    elif claim_type == "LIFECYCLE_DECLARATION":
        if not isinstance(value, str) or value not in _LIFECYCLES:
            raise ValueError("GAP-020 invalid lifecycle declaration")
    else:
        value = _label(value, "parent branch ID")
        if value == result["branch_id"]:
            raise ValueError("GAP-020 self-parent claim")
    return dict(result, branch_kind=kind, claim_type=claim_type,
                source_sha256=_digest(row["source_sha256"], "source_sha256"), value=value)


def register_abandoned_branch_recovery(*, manifest: dict | None = None) -> dict[str, Any]:
    """Register supplied reference claims, never infer history from silence.

    Branch IDs and family scope must be explicitly owner-mapped from evidence.
    Source and artifact hashes are caller declarations, not checked here.
    """
    result = {
        "schema": SCHEMA, "gap_id": "GAP-020", "transaction": 294,
        "severity": "MEDIUM", "gap_status": "OPEN_ABANDONED_BRANCH_RECOVERY_LIMITATION",
        "historical_branch_total": None, "historical_branch_coverage_percent": None,
        "lineage_completeness_verified": False, "source_bytes_verified": False,
        "source_authenticity_verified": False, "definition_reconstructed": False,
        "current_head_resolved": False, "branch_reactivated": False,
        "runtime_registration_performed": False, "source_state_mutated": False,
        "missing_artifact_proves_nonexistence": False,
        "missing_artifact_proves_abandonment": False, "owner_review_required": True,
        "manifest": None, "supplied_claim_count": None, "supplied_branch_count": None,
        "branches": None, "unresolved_parent_references": None,
    }
    if manifest is None:
        result["status"] = "WAITING_FOR_OWNER_SUPPLIED_BRANCH_REFERENCES"
        return result
    if not isinstance(manifest, dict) or set(manifest) != {
        "schema", "project_id", "capture_ref", "capture_sha256", "claims"
    } or manifest["schema"] != MANIFEST_SCHEMA:
        raise ValueError("GAP-020 invalid manifest envelope")
    project = _label(manifest["project_id"], "project_id")
    ref = _label(manifest["capture_ref"], "capture_ref")
    digest = _digest(manifest["capture_sha256"], "capture_sha256")
    rows = manifest["claims"]
    if not isinstance(rows, list) or len(rows) > _MAX_CLAIMS:
        raise ValueError("GAP-020 bounded claim list required")
    grouped = {}
    seen = set()
    claims = []
    for raw in rows:
        row = _claim(raw)
        if row["claim_id"] in seen:
            raise ValueError("GAP-020 duplicate claim ID")
        seen.add(row["claim_id"])
        claims.append(row)
        grouped.setdefault((row["family_id"], row["branch_id"]), []).append(row)

    branches, unresolved = [], []
    for (family, branch), items in sorted(grouped.items()):
        items.sort(key=lambda row: row["claim_id"])
        kinds = sorted({row["branch_kind"] for row in items if row["branch_kind"] != "UNKNOWN"})
        lifecycle = sorted({row["value"] for row in items if row["claim_type"] == "LIFECYCLE_DECLARATION"})
        parents = sorted({row["value"] for row in items if row["claim_type"] == "PARENT_REFERENCE"})
        artifacts = [row for row in items if row["claim_type"] == "ARTIFACT_REFERENCE"]
        by_artifact = {}
        for row in artifacts:
            value = row["value"]
            if value["artifact_sha256"] is not None:
                by_artifact.setdefault(value["artifact_ref"], set()).add(value["artifact_sha256"])
        artifact_conflicts = sorted(ref for ref, hashes in by_artifact.items() if len(hashes) > 1)
        for parent in parents:
            if (family, parent) not in grouped:
                unresolved.append({"family_id": family, "branch_id": branch,
                                   "referenced_parent_id": parent,
                                   "source_claim_ids": [r["claim_id"] for r in items
                                       if r["claim_type"] == "PARENT_REFERENCE" and r["value"] == parent]})
        branches.append({
            "family_id": family, "branch_id": branch, "claims": items,
            "branch_kind_claims": kinds, "lifecycle_claims": lifecycle,
            "parent_branch_id_claims": parents,
            "branch_kind_claims_differ": len(kinds) > 1,
            "lifecycle_claims_differ": len(lifecycle) > 1,
            "parent_claims_differ": len(parents) > 1,
            "artifact_digest_conflict_refs": artifact_conflicts,
            "artifact_reference_status": "REFERENCE_SUPPLIED_UNVERIFIED" if artifacts
                else "NO_ARTIFACT_REFERENCE_SUPPLIED",
            "existence_verified": False, "lifecycle_verified": False,
            "historical_lifecycle_status": "UNKNOWN", "historical_definition_status": "UNKNOWN",
            "parent_lineage_verified": False, "eligible_for_automatic_reactivation": False,
        })
    # Canonical claim identity is independent of list order; no temporal
    # precedence is inferred from the ordering of IDs, claims or labels.
    canonical = {"schema": MANIFEST_SCHEMA, "project_id": project,
                 "capture_ref": ref, "capture_sha256": digest,
                 "claims": sorted(claims, key=lambda row: row["claim_id"])}
    result.update({
        "status": "BOUNDED_BRANCH_CLAIMS_RECORDED_GAP_REMAINS_OPEN",
        "manifest": {"project_id": project, "capture_ref": ref, "capture_sha256": digest,
            "manifest_claim_sha256": hashlib.sha256(json.dumps(
                canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                allow_nan=False).encode("utf-8")).hexdigest()},
        "supplied_claim_count": len(claims), "supplied_branch_count": len(branches),
        "branches": branches, "unresolved_parent_references": unresolved,
    })
    return result
