"""CAP-231 / REP-018 Formal EOD Master Wall: source-bounded report projection.

A stored EOD close or formal-state inventory does not authenticate a completed
native EOD close, frozen wall, versioned branch carry, or validated readback.
Legacy migration wall snapshots and head seeds never become current formal
measurements merely by appearing in a relation-scoped response.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-FORMAL-EOD-MASTER-WALL-REPORT-1.0"
ERROR = "MSC-FORMAL-EOD-MASTER-WALL-231"
SOURCE_FIELDS = (
    "eod_closes",
    "formal_states",
    "snapshots",
    "migration_wall_snapshots",
    "migration_head_seeds",
)
REPORT_OBLIGATIONS = (
    "frozen_formal_state",
    "formal_delta_and_morphology",
    "open_branch_carry",
    "selection_and_enactment",
    "exact_source_horizon",
    "close_writeback_and_readback",
)
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_formal_eod_master_wall_report(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Report only bounded source inventory, never inferred frozen wall state."""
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
    for field in SOURCE_FIELDS:
        raw = state.get(field) if relation_id else None
        if raw is not None and (
            not isinstance(raw, list)
            or any(
                not isinstance(item, dict)
                or item.get("relation_id") != relation_id
                for item in raw
            )
        ):
            raise ValueError(ERROR + ": requires relation-matched object rows for " + field)
        sources[field] = raw

    slots: list[dict[str, Any]] = []
    for field in SOURCE_FIELDS:
        value = sources[field]
        present = value is not None
        status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                  else "NO_OP" if not value else "PARTIAL")
        slots.append({
            "field_id": field,
            "status": status,
            "source_present": present,
            "source_key": field if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            "record_count": len(value) if present else None,
            "record_count_kind": "BOUNDED_INVENTORY_ROWS" if present else None,
            "value": None,
            "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {k: sum(slot["status"] == k for slot in slots) for k in STATUSES}
    status = "NO_OP" if relation_id is None else "PARTIAL" if counts["PARTIAL"] else "UNKNOWN"
    obligations = [
        {
            "field_id": field,
            "status": "NO_OP" if relation_id is None else "UNKNOWN",
            "verified": False,
            "value": None,
        }
        for field in REPORT_OBLIGATIONS
    ]
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-231",
        "audit_unit": "LT-AUDIT-MIG-231",
        "source_ref": "Learning Thor / REP-018 Formal EOD Master Wall",
        "report_id": "REP-018",
        "report_kind": "FORMAL_EOD_SOURCE_AUDIT_ONLY",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status,
        "slot_count": len(slots),
        "slots": slots,
        "slot_status_counts": counts,
        "report_obligations": obligations,
        "report_obligation_count": len(obligations),
        "frozen_formal_state_verified": False,
        "formal_delta_morphology_verified": False,
        "branch_carry_verified": False,
        "selection_enactment_verified": False,
        "exact_source_horizon_verified": False,
        "writeback_readback_verified": False,
        "native_close_receipt_verified": False,
        "legacy_import_separated_from_native": True,
        "migration_source_promoted_to_native_formal": False,
        "inventory_complete": False,
        "source_lineage_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "EOD rows, formal states, and migration inventories do not establish "
            "an authenticated frozen native wall, source clock, delta, morphology, "
            "branch carry, enactment, immutable close or matching readback."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_formal_or_live_wall": False,
            "mutates_historical_migration_state": False,
            "mutates_evidence_or_lineage": False,
            "mutates_selection_consent_or_gates": False,
            "runs_eod_replay_or_calibration": False,
            "creates_close_or_writeback_receipt": False,
            "promotes_historical_to_native": False,
            "infers_counterpart_private_state": False,
        },
    }
