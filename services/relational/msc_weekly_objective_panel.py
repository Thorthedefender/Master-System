"""CAP-226 weekly objective dashboard: relation-scoped, read-only source projection.

A weekly objective source is not a live growth plan or an executed objective.
CAP-176 owns objective install/carry/review and CAP-177 owns consolidation.
This panel never selects, activates, carries, or persists a weekly objective.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-WEEKLY-OBJECTIVE-PANEL-1.0"
ERROR = "MSC-WEEKLY-OBJECTIVE-PANEL-226"
SOURCE_FIELD = "weekly_growth_objective"
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_weekly_objective_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Report bounded source availability, never inferred growth or a current plan."""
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
        raise ValueError(ERROR + ": weekly objective source must be an object")
    if raw is not None and "relation_id" in raw and raw["relation_id"] != relation_id:
        raise ValueError(ERROR + ": cross-relation weekly objective source rejected")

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
        # Opaque top-level keys do not count completed goals or weeks.
        "record_count": len(raw) if present else None,
        "record_count_kind": "TOP_LEVEL_SOURCE_KEYS" if present else None,
        "value": None,
        "promoted_to_evidence": False,
        "completeness_verified": False,
    }
    counts = {key: int(slot_status == key) for key in STATUSES}
    panel_status = ("NO_OP" if relation_id is None else
                    "PARTIAL" if slot_status == "PARTIAL" else "UNKNOWN")

    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-226",
        "audit_unit": "LT-AUDIT-MIG-226",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": panel_status,
        "slot_count": 1,
        "slots": [slot],
        "slot_status_counts": counts,
        "weekly_objective_source_found": present,
        "source_relation_id_verified": raw is not None and raw.get("relation_id") == relation_id,
        "objective_identity_verified": False,
        "week_window_verified": False,
        "current_week_verified": False,
        "live_active_verified": False,
        "same_week_carry_verified": False,
        "growth_progress_verified": False,
        "sirius_clearance_verified": False,
        "historical_live_separation_verified": False,
        "owner_selection_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Weekly objective source presence does not establish the current "
            "week, objective identity, live activation, same-week carry, progress, "
            "Sirius clearance, historical/live separation, or an executed run."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_weekly_objective_or_growth_state": False,
            "mutates_counterpart_or_relationship_wall": False,
            "mutates_evidence_or_source_lineage": False,
            "mutates_calibration_consent_or_gates": False,
            "runs_weekly_objective_or_band_engine": False,
            "selects_or_activates_objective": False,
            "fabricates_growth_receipt": False,
        },
    }
