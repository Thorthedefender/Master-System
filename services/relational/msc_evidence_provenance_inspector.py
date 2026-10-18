"""CAP-237 / C03-C04 Evidence/Provenance inspector (read-only).

Inspect bounded source presence and redacted provenance-field completeness.
A source record, field presence, or native ingestion row does NOT validate source
identity, source tier, bitemporal cutoff, append-only integrity or consent.
Private payloads, hashes, identities and source references never leave this report.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-EVIDENCE-PROVENANCE-INSPECTOR-1.0"
ERROR = "MSC-EVIDENCE-PROVENANCE-INSPECTOR-237"
SOURCE_FIELDS = (("events", "NATIVE_EVENT_SOURCE_NOT_VERIFIED_PROVENANCE"), ("text_payloads", "TEXT_PAYLOAD_SOURCE_NOT_HASH_AUDIT"), ("text_correction_sequences", "TEXT_CORRECTION_SOURCE_NOT_LINEAGE_PROOF"), ("user_corrections", "USER_CORRECTIONS_NOT_AUTHORIZATION_PROOF"), ("audit", "AUDIT_RECORDS_NOT_APPEND_ONLY_CHAIN_PROOF"))
EVENT_PROVENANCE_FIELDS = ("source_kind", "source_ref", "source_revision_id", "evidence_unit_id", "source_tier", "event_time", "available_to_engine_at", "ingested_at")
INSPECTION_OBLIGATIONS = ("source_identity_and_revision", "evidence_unit_uniqueness", "source_tier_and_eligibility", "event_time_and_knowledge_cutoff", "raw_text_hash_integrity", "normalization_and_correction_lineage", "append_only_correction_and_audit_chain", "owner_attribution_and_consent_authority", "cross_fabric_provenance_reconciliation")
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")
MAX_ROWS = 200
SAMPLE_LIMIT = 10


def _has_declared_value(value: Any) -> bool:
    """Presence check only; never authenticate the underlying field."""
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


def build_evidence_provenance_inspector(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a redacted, read-only view of one verified relation's source snapshot."""
    relation_id = str(relation_id or "").strip() or None
    if relation_id is not None and len(relation_id) > 300:
        raise ValueError(ERROR + ": invalid relation scope")
    if relational_state is not None and (
        not isinstance(relational_state, Mapping)
        or not relation_id
        or relational_state.get("ok") is not True
        or not isinstance(relational_state.get("relations"), list)
        or len(relational_state["relations"]) != 1
        or not isinstance(relational_state["relations"][0], dict)
        or relational_state["relations"][0].get("relation_id") != relation_id
    ):
        raise ValueError(ERROR + ": requires verified single-relation source")

    state: Mapping[str, Any] = relational_state or {}
    sources: dict[str, list[dict[str, Any]] | None] = {}
    slots: list[dict[str, Any]] = []
    for field, lane in SOURCE_FIELDS:
        rows = state.get(field) if relation_id else None
        if rows is not None and (
            not isinstance(rows, list)
            or len(rows) > MAX_ROWS
            or any(not isinstance(row, dict) or
                   row.get("relation_id") != relation_id for row in rows)
        ):
            raise ValueError(ERROR + ": invalid relation-scoped bounded source " + field)
        sources[field] = rows
        present = rows is not None
        status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                  else "NO_OP" if not rows else "PARTIAL")
        slots.append({
            "field_id": field, "source_lane": lane, "status": status,
            "source_present": present,
            "source_key": field if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            "record_count": len(rows) if present else None,
            "record_count_kind": "BOUNDED_INVENTORY_ROWS" if present else None,
            "value": None, "promoted_to_evidence": False,
            "completeness_verified": False,
        })

    events = sources["events"]
    event_field_audit = []
    for field in EVENT_PROVENANCE_FIELDS:
        present_count = (
            sum(_has_declared_value(row.get(field)) for row in events)
            if events is not None else None
        )
        event_field_audit.append({
            "field_id": field,
            "status": ("NO_OP" if relation_id is None else
                       "UNKNOWN" if events is None else
                       "NO_OP" if not events else "PARTIAL"),
            "record_count_kind": "BOUNDED_EVENT_FIELD_PRESENCE",
            "present_count": present_count,
            "missing_count": len(events) - present_count if events is not None else None,
            "verified": False,
            "value": None,
        })
    event_samples = [
        {"ordinal": ordinal + 1,
         "missing_fields": [
             field for field in EVENT_PROVENANCE_FIELDS
             if not _has_declared_value(row.get(field))
         ],
         "provenance_verified": False}
        for ordinal, row in enumerate((events or [])[:SAMPLE_LIMIT])
    ]
    counts = {name: sum(s["status"] == name for s in slots) for name in STATUSES}
    overall = ("NO_OP" if relation_id is None else
               "PARTIAL" if counts["PARTIAL"] else "UNKNOWN")
    checks = [
        {"field_id": field,
         "status": "NO_OP" if relation_id is None else "UNKNOWN",
         "verified": False, "value": None}
        for field in INSPECTION_OBLIGATIONS
    ]
    return {
        "ok": True, "schema": SCHEMA,
        "source_capability": "CAP-237", "audit_unit": "LT-AUDIT-MIG-237",
        "source_ref": "Learning Thor C03/C04 Evidence/Provenance Inspector",
        "report_kind": "EVIDENCE_PROVENANCE_REDACTED_FIELD_INSPECTION_ONLY",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": overall, "slot_count": len(slots), "slots": slots,
        "slot_status_counts": counts,
        "event_provenance_field_count": len(event_field_audit),
        "event_field_audit": event_field_audit,
        "event_samples": event_samples,
        "event_sample_limit": SAMPLE_LIMIT,
        "inspection_obligations": checks,
        "inspection_obligation_count": len(checks),
        "source_project_parity_verified": False,
        "native_evidence_authenticity_verified": False,
        "source_identity_authenticated": False,
        "source_revision_authenticated": False,
        "evidence_unit_uniqueness_verified": False,
        "raw_text_hash_rechecked": False,
        "bitemporal_cutoff_verified": False,
        "correction_lineage_verified": False,
        "audit_chain_verified": False,
        "owner_authority_verified": False,
        "ingest_provenance_reconciled": False,
        "cross_relation_exposure": False,
        "source_payload_exposed": False,
        "source_reference_promoted_to_evidence": False,
        "bounded_inventories_complete": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "This is a 200-row bounded source-presence inspection, not an exhaustive "
            "provenance verifier. Missing fields are structural gaps; populated "
            "fields do not authenticate source identity, event clocks, raw-text "
            "hashes, corrections, append-only chain or authority. Cross-Fabric "
            "ingest reconciliation and C03/C04 behavior parity are unverified."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED", "read_only": True,
            "mutates_raw_evidence": False,
            "mutates_corrections_or_audit": False,
            "mutates_relational_wall_or_heads": False,
            "mutates_consent_or_gates": False,
            "promotes_source_tier": False,
            "executes_ingest_or_replay": False,
            "fabricates_provenance_receipt": False,
        },
    }
