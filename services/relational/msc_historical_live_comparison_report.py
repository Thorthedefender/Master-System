"""CAP-233 / REP-020: historical–live comparison source-availability report.

A comparison requires calendar-locked historical and live heads, source cutoffs,
verified gaps, gap velocity and morphology. Opaque source inventories do not
supply those facts. No hindsight backfill, replay, inference or wall writes.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-HISTORICAL-LIVE-COMPARISON-REPORT-1.0"
ERROR = "MSC-HISTORICAL-LIVE-COMPARISON-233"
SOURCE_FIELDS = (
    ("migration_wall_snapshots", "HISTORICAL_IMPORT"),
    ("migration_head_seeds", "HISTORICAL_IMPORT"),
    ("relationship_wall", "LIVE_CANDIDATE_UNVERIFIED"),
    ("events", "LIVE_CANDIDATE_UNVERIFIED"),
    ("current_heads", "LIVE_CANDIDATE_UNVERIFIED"),
    ("snapshots", "UNCLASSIFIED_SOURCE"),
)
REPORT_OBLIGATIONS = (
    "historical_state_at_cutoff",
    "live_state_at_matching_cutoff",
    "calendar_locked_alignment",
    "state_delta",
    "gap_inventory",
    "gap_velocity",
    "morphology_comparison",
)
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_historical_live_comparison_report(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Fail closed on scope drift while withholding all unsupported comparisons."""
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
    slots: list[dict[str, Any]] = []
    for field_id, lane in SOURCE_FIELDS:
        raw = state.get(field_id) if relation_id else None
        is_rows = field_id in ("migration_wall_snapshots", "migration_head_seeds", "events", "snapshots")
        if raw is not None:
            if is_rows:
                if not isinstance(raw, list) or any(
                    not isinstance(item, dict) or (
                        item.get("relation_id") != relation_id
                        if field_id != "events" else
                        item.get("relation_id") not in (None, relation_id)
                    ) for item in raw
                ):
                    raise ValueError(ERROR + ": requires relation-matched object rows for " + field_id)
            elif not isinstance(raw, dict):
                raise ValueError(ERROR + ": requires a source object for " + field_id)
            elif "relation_id" in raw and raw["relation_id"] != relation_id:
                raise ValueError(ERROR + ": cross-relation source rejected for " + field_id)
        present = raw is not None
        status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                  else "NO_OP" if not raw else "PARTIAL")
        slots.append({
            "field_id": field_id,
            "source_lane": lane,
            "status": status,
            "source_present": present,
            "source_key": field_id if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            "record_count": len(raw) if present else None,
            "record_count_kind": (
                "BOUNDED_INVENTORY_ROWS" if is_rows else "TOP_LEVEL_SOURCE_KEYS"
            ) if present else None,
            "value": None,
            "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {k: sum(slot["status"] == k for slot in slots) for k in STATUSES}
    status = "NO_OP" if relation_id is None else "PARTIAL" if counts["PARTIAL"] else "UNKNOWN"
    obligations = [
        {"field_id": field, "status": "NO_OP" if relation_id is None else "UNKNOWN",
         "verified": False, "value": None}
        for field in REPORT_OBLIGATIONS
    ]
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-233",
        "audit_unit": "LT-AUDIT-MIG-233",
        "source_ref": "Learning Thor / REP-020 Historical-vs-Live Comparison",
        "report_id": "REP-020",
        "report_kind": "HISTORICAL_LIVE_SOURCE_AUDIT_ONLY",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status,
        "slot_count": len(slots),
        "slots": slots,
        "slot_status_counts": counts,
        "report_obligations": obligations,
        "report_obligation_count": len(obligations),
        "historical_state_verified": False,
        "live_state_verified": False,
        "historical_live_calendar_lock_verified": False,
        "matched_cutoffs_verified": False,
        "state_delta_verified": False,
        "gap_inventory_verified": False,
        "gap_velocity_verified": False,
        "morphology_verified": False,
        "sample_coverage_verified": False,
        "hindsight_firewall_verified": False,
        "historical_source_promoted_to_live": False,
        "phase_shift_mode_applied": False,
        "inventory_complete": False,
        "source_lineage_verified": False,
        "persistence_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Inventory availability is not a calendar-locked comparison. Missing "
            "historical or live support remains unknown; events and snapshots "
            "cannot supply unobserved gaps, velocity or morphology."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_historical_or_live_wall": False,
            "mutates_formal_heads_or_source_cursors": False,
            "mutates_evidence_or_lineage": False,
            "mutates_consent_or_gates": False,
            "runs_replay_decode_or_recalibration": False,
            "creates_persisted_comparison_or_receipt": False,
            "infers_counterpart_private_state": False,
            "reclassifies_missing_coverage_as_negative": False,
        },
    }
