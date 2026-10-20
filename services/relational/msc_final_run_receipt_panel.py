"""CAP-229 Final Run Receipt: relation-bounded read-only source availability.

The canonical dashboard requires section 28. Source-reported success or an
imported historical EOD close is not a native runtime execution, authenticated
receipt, matching readback, or full acceptance. No receipt engine is invoked.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-FINAL-RUN-RECEIPT-PANEL-1.0"
ERROR = "MSC-FINAL-RUN-RECEIPT-229"
SOURCE_FIELD = "final_run_receipt"
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_final_run_receipt_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit an opaque receipt source, never assert its validity or result."""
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
    raw = state.get(SOURCE_FIELD) if relation_id else None
    if raw is not None and not isinstance(raw, dict):
        raise ValueError(ERROR + ": final run receipt source must be an object")
    if raw is not None and "relation_id" in raw and raw["relation_id"] != relation_id:
        raise ValueError(ERROR + ": cross-relation final run receipt source rejected")

    present = raw is not None
    slot_status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                   else "NO_OP" if not raw else "PARTIAL")
    slot = {
        "field_id": SOURCE_FIELD,
        "status": slot_status,
        "source_present": present,
        "source_key": SOURCE_FIELD if present else None,
        "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
        "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
        "record_count": len(raw) if present else None,
        "record_count_kind": "TOP_LEVEL_SOURCE_KEYS" if present else None,
        "value": None,
        "promoted_to_evidence": False,
        "completeness_verified": False,
    }
    counts = {key: int(slot_status == key) for key in STATUSES}
    status = ("NO_OP" if relation_id is None else
              "PARTIAL" if slot_status == "PARTIAL" else "UNKNOWN")
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-229",
        "audit_unit": "LT-AUDIT-MIG-229",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status,
        "slot_count": 1,
        "slots": [slot],
        "slot_status_counts": counts,
        "final_receipt_source_found": present,
        "source_relation_id_verified": raw is not None and raw.get("relation_id") == relation_id,
        "receipt_authenticity_verified": False,
        "receipt_run_identity_verified": False,
        "receipt_source_lineage_verified": False,
        "engine_execution_verified": False,
        "required_sections_passed_verified": False,
        "writeback_and_readback_verified": False,
        "horizon_consistency_verified": False,
        "historical_live_separation_verified": False,
        "native_receipt_verified": False,
        "post_repair_validation_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Receipt source presence or embedded PASS text is not proof of an "
            "authenticated native run, complete sections, durable writeback, "
            "matching readback, valid horizons, source lineage, or acceptance."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_receipts_or_runtime_state": False,
            "mutates_storage_or_historian": False,
            "mutates_evidence_or_relational_wall": False,
            "mutates_consent_gates_or_calibration": False,
            "runs_engines_or_writeback": False,
            "promotes_historical_close_to_native_receipt": False,
            "fabricates_receipt_or_validation_pass": False,
        },
    }
