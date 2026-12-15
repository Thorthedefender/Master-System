"""GAP-008: preserve historical version lineage without reconstructing definitions.

Offline metadata claims only. This is not a current-head resolver, executable
definition registry, or proof of historical behavior.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

SCHEMA = "MSC-HISTORICAL-VERSION-LINEAGE-REGISTER-1.0"
MANIFEST_SCHEMA = "MSC-HISTORICAL-VERSION-LINEAGE-MANIFEST-1.0"
_SHA = re.compile(r"[0-9a-f]{64}")
_STATES = frozenset({"ABSENT", "PARTIAL_CLAIM", "COMPLETE_CLAIM", "UNKNOWN"})


def _text(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value.strip() or value != value.strip()
            or len(value) > 1000 or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError("GAP-008 invalid " + field)
    return value


def _refs(value: Any) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ValueError("GAP-008 requires source references")
    refs = [_text(v, "source reference") for v in value]
    if len(set(refs)) != len(refs):
        raise ValueError("GAP-008 duplicate source reference")
    return sorted(refs)


def _version(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "family_id", "version_id", "lineage_refs", "definition_claim",
        "definition_ref", "definition_sha256_claim"
    }:
        raise ValueError("GAP-008 invalid version envelope")
    family = _text(value["family_id"], "family ID")
    version = _text(value["version_id"], "version ID")
    refs = _refs(value["lineage_refs"])
    state, ref, digest = (value["definition_claim"], value["definition_ref"],
                          value["definition_sha256_claim"])
    if not isinstance(state, str) or state not in _STATES:
        raise ValueError("GAP-008 invalid definition claim")
    if state in {"ABSENT", "UNKNOWN"}:
        if ref is not None or digest is not None:
            raise ValueError("GAP-008 absent/unknown definition cannot carry definition claims")
    else:
        ref = _text(ref, "definition reference")
        if digest is not None and (not isinstance(digest, str) or not _SHA.fullmatch(digest)):
            raise ValueError("GAP-008 invalid definition digest claim")
    return {"family_id": family, "version_id": version, "lineage_refs": refs,
            "definition_claim": state, "definition_ref": ref,
            "definition_sha256_claim": digest}


def _edge(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "family_id", "older_version_id", "successor_version_id", "source_refs"
    }:
        raise ValueError("GAP-008 invalid supersession envelope")
    family = _text(value["family_id"], "family ID")
    older = _text(value["older_version_id"], "older version ID")
    newer = _text(value["successor_version_id"], "successor version ID")
    if older == newer:
        raise ValueError("GAP-008 self-supersession claim")
    return {"family_id": family, "older_version_id": older,
            "successor_version_id": newer, "source_refs": _refs(value["source_refs"])}


def _version_key(row: dict) -> tuple[str, str]:
    return row["family_id"], row["version_id"]


def _edge_key(row: dict) -> tuple[str, str, str]:
    return row["family_id"], row["older_version_id"], row["successor_version_id"]


def register_historical_version_lineage(*, manifest: dict | None = None) -> dict[str, Any]:
    """Preserve supplied references; never infer chronology or select a head."""
    inventory = None
    rows = []
    edges = []
    if manifest is not None:
        if not isinstance(manifest, dict) or set(manifest) != {
            "schema", "project_id", "source_ref", "versions", "supersession_claims"
        } or manifest["schema"] != MANIFEST_SCHEMA:
            raise ValueError("GAP-008 invalid manifest envelope")
        project = _text(manifest["project_id"], "project ID")
        source = _text(manifest["source_ref"], "capture reference")
        if not isinstance(manifest["versions"], list) or not isinstance(manifest["supersession_claims"], list):
            raise ValueError("GAP-008 versions and supersession claims must be lists")
        versions = sorted((_version(v) for v in manifest["versions"]), key=_version_key)
        supplied_edges = sorted((_edge(e) for e in manifest["supersession_claims"]), key=_edge_key)
        keys = {_version_key(v) for v in versions}
        if len(keys) != len(versions):
            raise ValueError("GAP-008 duplicate scoped version identity")
        if len({_edge_key(e) for e in supplied_edges}) != len(supplied_edges):
            raise ValueError("GAP-008 duplicate supersession claim")
        canonical = {"schema": MANIFEST_SCHEMA, "project_id": project, "source_ref": source,
                     "versions": versions, "supersession_claims": supplied_edges}
        data = json.dumps(canonical, sort_keys=True, ensure_ascii=True,
                          separators=(",", ":"), allow_nan=False)
        inventory = {"project_id": project, "source_ref": source,
                     "manifest_claim_sha256": hashlib.sha256(data.encode("utf-8")).hexdigest(),
                     "supplied_version_count": len(versions),
                     "supplied_supersession_claim_count": len(supplied_edges)}
        rows = [dict(v, historical_definition_status="UNKNOWN",
                     historical_behavior_status="UNKNOWN",
                     definition_bytes_verified=False, definition_completeness_verified=False)
                for v in versions]
        missing_refs = {}
        for edge in supplied_edges:
            family = edge["family_id"]
            missing = []
            for version in (edge["older_version_id"], edge["successor_version_id"]):
                key = (family, version)
                if key not in keys:
                    missing.append(version)
                    missing_refs.setdefault(key, set()).update(edge["source_refs"])
            edges.append(dict(edge, missing_version_record_ids=sorted(missing),
                              supersession_verified=False))
        for (family, version), refs in sorted(missing_refs.items()):
            rows.append({"family_id": family, "version_id": version,
                         "lineage_refs": sorted(refs), "definition_claim": "UNKNOWN",
                         "definition_ref": None, "definition_sha256_claim": None,
                         "historical_definition_status": "UNKNOWN",
                         "historical_behavior_status": "UNKNOWN",
                         "definition_bytes_verified": False,
                         "definition_completeness_verified": False})
        rows.sort(key=_version_key)
    return {
        "schema": SCHEMA,
        "gap_status": "OPEN_HISTORICAL_DEFINITION_LIMITATION",
        "inventory_supplied": manifest is not None,
        "inventory": inventory,
        "versions": rows,
        "supersession_claims": edges,
        "historical_version_count": None,
        "lineage_completeness_verified": False,
        "lineage_consistency_verified": False,
        "historical_definition_parity_verified": False,
        "historical_behavior_parity_verified": False,
        "current_head_resolved": False,
        "current_head_promoted": False,
        "definition_reconstructed": False,
        "native_ingest_performed": False,
    }
