"""CAP-228: read-only Persistence Result / Writeback Verification dashboard.

Presence of a receipt ID, report, horizon, or stored source object cannot prove
a write happened, readback matches, a transaction was atomic, or that it survived
a restart. The nine writeback fields are locked to GE_Dashboard_Schema.json.
No persistence or writeback is executed by this presentation module.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-PERSISTENCE-WRITEBACK-PANEL-1.0"
ERROR = "MSC-PERSISTENCE-WRITEBACK-228"
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")
SECTION_SOURCES = {
    "PERSISTENCE_RESULT": "persistence_result",
    "WRITEBACK_VERIFICATION": "writeback_verification",
}
WRITEBACK_FIELDS = (
    "event_ledger_horizon",
    "timeline_index_horizon",
    "temporal_learning_horizon",
    "daily_state_date",
    "event_register_horizon",
    "runtime_state_date",
    "current_heads_date",
    "writeback_receipt_id",
    "repair_report_status",
)


def build_persistence_writeback_panel(
    *,
    section_id: str,
    relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """A bounded, redacted projection of one of two source-audit sections."""
    if section_id not in SECTION_SOURCES:
        raise ValueError(ERROR + ": unsupported canonical section")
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
    source_field = SECTION_SOURCES[section_id]
    raw = state.get(source_field) if relation_id else None
    if raw is not None and not isinstance(raw, dict):
        raise ValueError(ERROR + ": persistence/writeback source must be an object")
    if raw is not None and "relation_id" in raw and raw["relation_id"] != relation_id:
        raise ValueError(ERROR + ": cross-relation persistence/writeback source rejected")
    present_source = raw is not None
    data: Mapping[str, Any] = raw or {}
    fields = ("persistence_result",) if section_id == "PERSISTENCE_RESULT" else WRITEBACK_FIELDS
    slots: list[dict[str, Any]] = []

    for field_id in fields:
        value = raw if section_id == "PERSISTENCE_RESULT" else data.get(field_id)
        present = bool(relation_id) and (
            present_source if section_id == "PERSISTENCE_RESULT" else
            field_id in data and value is not None
        )
        known_empty = present and isinstance(value, (dict, list, str)) and not value
        status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                  else "NO_OP" if known_empty else "PARTIAL")
        slots.append({
            "field_id": field_id,
            "status": status,
            "source_present": bool(present),
            "source_key": source_field if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            # A persistence object key count is not persisted records or verified writes.
            "record_count": len(raw) if present and section_id == "PERSISTENCE_RESULT" else None,
            "record_count_kind": (
                "TOP_LEVEL_SOURCE_KEYS" if present and section_id == "PERSISTENCE_RESULT" else None
            ),
            "value": None,
            "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {key: sum(slot["status"] == key for slot in slots) for key in STATUSES}
    status = ("NO_OP" if relation_id is None else
              "PARTIAL" if counts["PARTIAL"] else "UNKNOWN")

    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-228",
        "audit_unit": "LT-AUDIT-MIG-228",
        "source_ref": "GE_Dashboard_Schema.json",
        "section_id": section_id,
        "source_key": source_field,
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status,
        "slot_count": len(slots),
        "slots": slots,
        "slot_status_counts": counts,
        "source_object_found": present_source,
        "source_relation_id_verified": raw is not None and raw.get("relation_id") == relation_id,
        "source_receipt_id_found": (
            section_id == "WRITEBACK_VERIFICATION"
            and "writeback_receipt_id" in data
            and data["writeback_receipt_id"] is not None
        ),
        "persisted_state_verified": False,
        "writeback_executed_verified": False,
        "readback_consistency_verified": False,
        "write_atomicity_verified": False,
        "restart_durability_verified": False,
        "horizon_coherence_verified": False,
        "receipt_authenticity_verified": False,
        "repair_report_verified": False,
        "source_lineage_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Source result or receipt availability is not verified persistence, "
            "write execution, atomicity, horizon coherence, durable readback, "
            "a matching source lineage, or a successful run."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "writes_storage_or_head_state": False,
            "mutates_event_ledger_or_historian": False,
            "mutates_runtime_or_relation_state": False,
            "mutates_consent_gates_or_calibration": False,
            "runs_persistence_or_readback": False,
            "fabricates_receipt_or_repair_report": False,
        },
    }
