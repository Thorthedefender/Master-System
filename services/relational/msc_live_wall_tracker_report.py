"""CAP-230 / REP-017: bounded, read-only Live Wall Tracker report projection.

Source inventories cannot establish a current live wall, correct packet order,
an exact horizon, a decoded observation, an observed delta or an active branch.
This projection does not replay, recalibrate, freeze, or write any wall.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-LIVE-WALL-TRACKER-REPORT-1.0"
ERROR = "MSC-LIVE-WALL-TRACKER-230"
SOURCE_FIELDS = ("relationship_wall", "snapshots", "events", "data_horizons", "current_heads")
REPORT_OBLIGATIONS = (
    "exact_source_horizon",
    "packet_chronology",
    "decoder_provenance",
    "live_delta_or_hold",
    "confidence_and_coverage",
    "open_cross_day_branches",
)
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_live_wall_tracker_report(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Expose source inventories only; never assert a verified live wall or horizon."""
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
    sources: dict[str, Any] = {}
    for field in SOURCE_FIELDS:
        raw = state.get(field) if relation_id else None
        expected = list if field in ("snapshots", "events") else dict
        if raw is not None and not isinstance(raw, expected):
            raise ValueError(ERROR + ": invalid source type for " + field)
        if field == "snapshots" and raw is not None and any(
            not isinstance(item, dict) or item.get("relation_id") != relation_id
            for item in raw
        ):
            raise ValueError(ERROR + ": cross-relation snapshot rejected")
        if field == "events" and raw is not None and any(
            not isinstance(item, dict) or (
                item.get("relation_id") is not None and item["relation_id"] != relation_id
            ) for item in raw
        ):
            raise ValueError(ERROR + ": cross-relation event rejected")
        if isinstance(raw, dict) and "relation_id" in raw and raw["relation_id"] != relation_id:
            raise ValueError(ERROR + ": cross-relation source rejected")
        sources[field] = raw

    slots: list[dict[str, Any]] = []
    for field in SOURCE_FIELDS:
        raw = sources[field]
        present = raw is not None
        slot_status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                       else "NO_OP" if not raw else "PARTIAL")
        slots.append({
            "field_id": field,
            "status": slot_status,
            "source_present": present,
            "source_key": field if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            "record_count": len(raw) if present else None,
            "record_count_kind": (
                "INVENTORY_ROWS" if field in ("snapshots", "events") else "TOP_LEVEL_SOURCE_KEYS"
            ) if present else None,
            "value": None,
            "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {st: sum(slot["status"] == st for slot in slots) for st in STATUSES}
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
        "source_capability": "CAP-230",
        "audit_unit": "LT-AUDIT-MIG-230",
        "source_ref": "Learning Thor / REP-017 Live Wall Tracker",
        "report_id": "REP-017",
        "report_kind": "VERSIONED_LIVE_SOURCE_AUDIT_ONLY",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status,
        "slot_count": len(slots),
        "slots": slots,
        "slot_status_counts": counts,
        "report_obligations": obligations,
        "report_obligation_count": len(obligations),
        "actual_packet_horizon_verified": False,
        "chronology_verified": False,
        "decoder_verified": False,
        "live_wall_currentness_verified": False,
        "live_vs_formal_separation_verified": False,
        "delta_or_hold_verified": False,
        "confidence_verified": False,
        "open_branches_verified": False,
        "packet_inventory_complete": False,
        "source_lineage_verified": False,
        "persistence_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Source references and bounded event/snapshot inventories are not "
            "a reconstructed packet chronology, exact source horizon, decoded "
            "change, calibrated confidence, current live wall or completed report."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_live_wall_or_snapshots": False,
            "mutates_formal_or_historical_wall": False,
            "mutates_evidence_or_source_lineage": False,
            "mutates_consent_or_gates": False,
            "runs_ingest_decode_replay_or_calibration": False,
            "creates_persisted_report_or_receipt": False,
            "infers_counterpart_private_state": False,
        },
    }
