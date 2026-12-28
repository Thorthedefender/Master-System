"""GAP-005: preserve logical provenance without claiming raw archival parity.

This offline register records supplied access and authorization claims only.
It neither retrieves nor materializes content and cannot grant permission.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

SCHEMA = "MSC-RETRIEVAL-ONLY-SOURCE-REGISTER-1.0"
MANIFEST_SCHEMA = "MSC-PROJECT-LOGICAL-SOURCE-INVENTORY-1.0"
_KINDS = frozenset({"PROJECT_KNOWLEDGE", "CONNECTOR_SYNCED"})
_ACCESS = frozenset({"RETRIEVAL_ONLY", "RAW_MATERIALIZABLE_CLAIM",
                     "UNAVAILABLE", "UNKNOWN"})
_AUTHORIZATION = frozenset({"AUTHORIZED_CLAIM", "NOT_AUTHORIZED", "UNKNOWN"})


def _text(value: Any, name: str) -> str:
    if (not isinstance(value, str) or not value.strip() or value != value.strip()
            or len(value) > 1000 or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError("GAP-005 invalid " + name)
    return value


def _enum(value: Any, allowed: frozenset, name: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError("GAP-005 invalid " + name)
    return value


def _record(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "source_kind", "source_namespace", "logical_source_id", "version_ref",
        "citation_refs", "access_claim", "raw_authorization_claim"
    }:
        raise ValueError("GAP-005 invalid source record envelope")
    kind = _enum(value["source_kind"], _KINDS, "source kind")
    namespace = _text(value["source_namespace"], "source namespace")
    source = _text(value["logical_source_id"], "logical source ID")
    version = value["version_ref"]
    if version is not None:
        version = _text(version, "version reference")
    citations = value["citation_refs"]
    if not isinstance(citations, list):
        raise ValueError("GAP-005 citation references must be a list")
    citations = [_text(c, "citation reference") for c in citations]
    if len(set(citations)) != len(citations):
        raise ValueError("GAP-005 duplicate citation reference")
    access = _enum(value["access_claim"], _ACCESS, "access claim")
    auth = _enum(value["raw_authorization_claim"], _AUTHORIZATION, "authorization claim")
    if access == "RETRIEVAL_ONLY" and not citations:
        raise ValueError("GAP-005 retrieval-only source requires citation provenance")
    return {"source_kind": kind, "source_namespace": namespace,
            "logical_source_id": source, "version_ref": version,
            "citation_refs": sorted(citations), "access_claim": access,
            "raw_authorization_claim": auth}


def _key(record: dict[str, Any]) -> tuple[str, str, str]:
    return (record["source_kind"], record["source_namespace"],
            record["logical_source_id"])


def _disposition(record: dict[str, Any]) -> str:
    access, auth = record["access_claim"], record["raw_authorization_claim"]
    if access == "RETRIEVAL_ONLY":
        return "LOGICAL_PROVENANCE_ONLY"
    if auth == "NOT_AUTHORIZED":
        return "RAW_ACCESS_NOT_AUTHORIZED"
    if access == "UNAVAILABLE":
        return "RAW_ACCESS_UNAVAILABLE_CLAIM"
    if access == "UNKNOWN":
        return "UNKNOWN_RAW_ACCESS"
    if auth != "AUTHORIZED_CLAIM":
        return "RAW_AUTHORIZATION_UNCONFIRMED"
    return "CANDIDATE_FOR_INDEPENDENT_RAW_ACCESS_REVIEW"


def register_logical_sources(*, manifest: dict | None = None) -> dict[str, Any]:
    """Normalize one supplied Project inventory without any external I/O.

    Each logical source occurs once per capture; version references may be
    unknown. Citation locators are opaque claims, not authenticated citations.
    """
    inventory = None
    rows = []
    if manifest is not None:
        if not isinstance(manifest, dict) or set(manifest) != {
            "schema", "project_id", "source_ref", "records"
        } or manifest["schema"] != MANIFEST_SCHEMA:
            raise ValueError("GAP-005 invalid inventory envelope")
        project_id = _text(manifest["project_id"], "project ID")
        source_ref = _text(manifest["source_ref"], "source capture reference")
        if not isinstance(manifest["records"], list):
            raise ValueError("GAP-005 records must be a list")
        normalized = sorted((_record(r) for r in manifest["records"]), key=_key)
        if len({_key(r) for r in normalized}) != len(normalized):
            raise ValueError("GAP-005 duplicate logical source identity")
        canonical = {"schema": MANIFEST_SCHEMA, "project_id": project_id,
                     "source_ref": source_ref, "records": normalized}
        payload = json.dumps(canonical, sort_keys=True, ensure_ascii=True,
                             separators=(",", ":"), allow_nan=False)
        inventory = {"project_id": project_id, "source_ref": source_ref,
                     "supplied_logical_source_count": len(normalized),
                     "manifest_claim_sha256": hashlib.sha256(payload.encode("utf-8")).hexdigest()}
        rows = [dict(r, disposition=_disposition(r), citation_verified=False,
                     raw_authorization_verified=False, raw_bytes_verified=False,
                     materialization_permitted=False, materialization_performed=False)
                for r in normalized]
    return {
        "schema": SCHEMA,
        "gap_status": "OPEN_RETRIEVAL_ONLY_SOURCE_LIMITATION",
        "inventory_supplied": manifest is not None,
        "inventory": inventory,
        "sources": rows,
        "total_project_logical_source_count": None,
        "inventory_completeness_verified": False,
        "citation_provenance_verified": False,
        "raw_access_verified": False,
        "raw_authorization_verified": False,
        "raw_materialization_performed": False,
        "byte_archival_parity_verified": False,
        "native_ingest_performed": False,
    }
