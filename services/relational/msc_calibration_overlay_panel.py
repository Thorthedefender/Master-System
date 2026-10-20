"""CAP-225: source-bounded, read-only Calibration Live Overlay panel.

A present calibration source is not an installed profile, an owner approval,
a validated floor, an executed calibration or a writeback receipt. This
projection does not invoke or replace the native calibration services.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-CALIBRATION-OVERLAY-PANEL-1.0"
ERROR = "MSC-CALIBRATION-OVERLAY-225"
SOURCE_FIELD = "calibration_live_overlay"
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_calibration_overlay_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Inspect only an opaque calibration source for one verified relation."""
    relation_id = str(relation_id or "").strip() or None
    if relation_id is not None and len(relation_id) > 300:
        raise ValueError(ERROR + ": invalid relation scope")
    if relational_state is not None and (
        not relation_id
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
        raise ValueError(ERROR + ": calibration source must be an object")
    if raw is not None and "relation_id" in raw and raw["relation_id"] != relation_id:
        raise ValueError(ERROR + ": cross-relation calibration source rejected")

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
        # Source key count is not a calibrated parameter count or installed profile.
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
        "source_capability": "CAP-225",
        "audit_unit": "LT-AUDIT-MIG-225",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": panel_status,
        "slot_count": 1,
        "slots": [slot],
        "slot_status_counts": counts,
        "calibration_source_found": present,
        "source_relation_id_verified": raw is not None and raw.get("relation_id") == relation_id,
        "calibration_profile_verified": False,
        "calibration_values_verified": False,
        "source_lineage_verified": False,
        "overlay_currentness_verified": False,
        "historical_live_separation_verified": False,
        "owner_promotion_verified": False,
        "consent_and_gates_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Calibration source availability does not validate a profile, "
            "a calibration value, source lineage, currentness, historical "
            "separation, owner promotion, gate authority or execution."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_calibration_profiles_or_floors": False,
            "mutates_relational_wall_or_live_state": False,
            "mutates_evidence_or_source_lineage": False,
            "mutates_consent_or_gates": False,
            "runs_calibration_or_promotion": False,
            "fabricates_calibration_receipt": False,
        },
    }
