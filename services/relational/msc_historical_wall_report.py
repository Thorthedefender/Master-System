"""CAP-232 / REP-019 Historical Wall report — bounded read-only historical inventory.

Imported migration wall snapshots and head seeds remain historical references,
not native or live wall state. Source records alone do not establish a
calendar-locked reconstruction, topology, frontier or supported numeric output.
No replay, calibration, ingestion, EOD close or writeback is executed.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-HISTORICAL-WALL-REPORT-1.0"
ERROR = "MSC-HISTORICAL-WALL-REPORT-232"
SOURCE_FIELDS = (
    "migration_wall_snapshots",
    "migration_head_seeds",
    "snapshots",
    "eod_closes",
    "measurement_cutovers",
)
REPORT_OBLIGATIONS = (
    "historical_source_horizon",
    "historical_wall_topology",
    "historical_frontier",
    "source_cutoff_and_calendar_lock",
    "model_and_decoder_version_pin",
    "historical_numeric_support",
)
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_historical_wall_report(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Inventory bounded historical inputs while refusing unearned results."""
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
                not isinstance(item, dict) or item.get("relation_id") != relation_id
                for item in raw
            )
        ):
            raise ValueError(ERROR + ": requires relation-matched object rows for " + field)
        sources[field] = raw

    slots = []
    for field in SOURCE_FIELDS:
        rows = sources[field]
        present = rows is not None
        status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                  else "NO_OP" if not rows else "PARTIAL")
        slots.append({
            "field_id": field,
            "status": status,
            "source_present": present,
            "source_key": field if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            "record_count": len(rows) if present else None,
            "record_count_kind": "BOUNDED_INVENTORY_ROWS" if present else None,
            "value": None,
            "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {key: sum(slot["status"] == key for slot in slots) for key in STATUSES}
    status = "NO_OP" if relation_id is None else "PARTIAL" if counts["PARTIAL"] else "UNKNOWN"
    obligations = [
        {
            "field_id": key,
            "status": "NO_OP" if relation_id is None else "UNKNOWN",
            "verified": False,
            "value": None,
        }
        for key in REPORT_OBLIGATIONS
    ]
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-232",
        "audit_unit": "LT-AUDIT-MIG-232",
        "source_ref": "Learning Thor / REP-019 Historical Wall",
        "report_id": "REP-019",
        "report_kind": "HISTORICAL_SOURCE_AUDIT_ONLY",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status,
        "slot_count": len(slots),
        "slots": slots,
        "slot_status_counts": counts,
        "report_obligations": obligations,
        "report_obligation_count": len(obligations),
        "historical_state_reconstructed_verified": False,
        "source_cutoff_verified": False,
        "topology_verified": False,
        "frontier_verified": False,
        "historical_numeric_support_verified": False,
        "calendar_lock_verified": False,
        "version_pin_verified": False,
        "source_lineage_verified": False,
        "historical_vs_live_separation_verified": False,
        "legacy_import_promoted_to_native": False,
        "hindsight_used_as_historical_evidence": False,
        "inventory_complete": False,
        "persistence_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Historical source inventories are not replay-verified calendar-locked "
            "wall state, topology or frontier; unsupported numbers remain unknown. "
            "Migration records never promote themselves to native or live authority."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_historical_sources_or_imports": False,
            "mutates_live_or_formal_wall": False,
            "mutates_evidence_or_lineage": False,
            "mutates_consent_or_gates": False,
            "runs_replay_recalibration_or_ingest": False,
            "creates_persisted_wall_or_receipt": False,
            "promotes_historical_to_native": False,
            "infers_counterpart_private_state": False,
        },
    }
