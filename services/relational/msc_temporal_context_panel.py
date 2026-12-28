"""CAP-223 Temporal Context: bounded read-only source-availability panel.

The canonical GE_Dashboard_Schema.json identifies TEMPORAL_CONTEXT_AND_WINDOWS,
but mere presence of a temporal source cannot validate timestamps, observation
windows, cross-day censoring, local time zones, or live-currentness. This
projection never performs chronology reconciliation or source writeback.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-TEMPORAL-CONTEXT-PANEL-1.0"
ERROR = "MSC-TEMPORAL-CONTEXT-223"
SOURCE_FIELD = "temporal_context_and_windows"
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_temporal_context_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit one verified relation's opaque temporal source without interpreting it."""
    relation_id = str(relation_id or "").strip() or None
    if relation_id is not None and len(relation_id) > 300:
        raise ValueError(ERROR + ": invalid relation scope")
    if relational_state is not None and (
        not relation_id or relational_state.get("ok") is not True
        or not isinstance(relational_state.get("relations"), list)
        or len(relational_state["relations"]) != 1
        or not isinstance(relational_state["relations"][0], dict)
        or relational_state["relations"][0].get("relation_id") != relation_id
    ):
        raise ValueError(ERROR + ": requires verified single-relation source")

    state: Mapping[str, Any] = relational_state or {}
    raw = state.get(SOURCE_FIELD) if relation_id else None
    if raw is not None and not isinstance(raw, dict):
        raise ValueError(ERROR + ": temporal source must be an object")
    if raw is not None and "relation_id" in raw and raw["relation_id"] != relation_id:
        raise ValueError(ERROR + ": cross-relation temporal source rejected")

    present = raw is not None
    status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
              else "NO_OP" if not raw else "PARTIAL")
    slot = {
        "field_id": SOURCE_FIELD,
        "status": status,
        "source_present": present,
        "source_key": SOURCE_FIELD if present else None,
        "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
        "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
        # This counts top-level source keys, never verified time windows.
        "record_count": len(raw) if present else None,
        "record_count_kind": "TOP_LEVEL_SOURCE_KEYS" if present else None,
        "value": None,
        "promoted_to_evidence": False,
        "completeness_verified": False,
    }
    counts = {key: int(status == key) for key in STATUSES}
    panel_status = ("NO_OP" if relation_id is None else
                    "PARTIAL" if status == "PARTIAL" else "UNKNOWN")
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-223",
        "audit_unit": "LT-AUDIT-MIG-223",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": panel_status,
        "slot_count": 1,
        "slots": [slot],
        "slot_status_counts": counts,
        "temporal_source_found": present,
        "source_relation_id_verified": (
            raw is not None and raw.get("relation_id") == relation_id
        ),
        "source_timestamps_verified": False,
        "availability_windows_verified": False,
        "timezone_alignment_verified": False,
        "cross_day_censoring_verified": False,
        "live_recency_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Temporal source availability is not an observed event time, "
            "validated timezone/window, current-day horizon, cross-day "
            "chronology, or executable temporal reconciliation."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_temporal_history_or_runtime": False,
            "mutates_evidence_or_timestamps": False,
            "mutates_relational_wall_or_calibration": False,
            "mutates_consent_or_gates": False,
            "runs_temporal_engine_or_censoring": False,
            "fabricates_time_window_or_receipt": False,
        },
    }
