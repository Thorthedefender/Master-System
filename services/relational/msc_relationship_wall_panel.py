"""CAP-221 Relationship Wall: guarded read-only canonical source inventory.

GE_Dashboard_Schema.json reserves RELATIONSHIP_WALL; neither presence of an
opaque wall object nor a snapshot inventory certifies observed relationship
state, R/S bands, currentness, calibration or authoritative persistence.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-RELATIONSHIP-WALL-PANEL-1.0"
ERROR = "MSC-RELATIONSHIP-WALL-221"
SOURCE_FIELDS = ("relationship_wall", "snapshots")
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_relationship_wall_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Describe only relation-bounded source availability; never run wall engines."""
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
    wall = state.get("relationship_wall") if relation_id else None
    snapshots = state.get("snapshots") if relation_id else None
    if wall is not None and not isinstance(wall, dict):
        raise ValueError(ERROR + ": relationship_wall must be an object")
    if snapshots is not None and not isinstance(snapshots, list):
        raise ValueError(ERROR + ": snapshots must be a list")
    if snapshots is not None and any(
        not isinstance(snapshot, dict) or snapshot.get("relation_id") != relation_id
        for snapshot in snapshots
    ):
        raise ValueError(ERROR + ": snapshots must be scoped to the verified relation")

    slots: list[dict[str, Any]] = []
    for field_id, source in (("relationship_wall", wall), ("snapshots", snapshots)):
        present = source is not None
        status = ("NO_OP" if relation_id is None else
                  "UNKNOWN" if not present else
                  "NO_OP" if not source else "PARTIAL")
        slots.append({
            "field_id": field_id,
            "status": status,
            "source_present": present,
            "source_key": field_id if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            "record_count": len(source) if present else None,
            "value": None,
            "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {status: sum(slot["status"] == status for slot in slots) for status in STATUSES}
    panel_status = ("NO_OP" if relation_id is None else
                    "PARTIAL" if counts["PARTIAL"] else "UNKNOWN")
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-221",
        "audit_unit": "LT-AUDIT-MIG-221",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": panel_status,
        "slot_count": len(slots),
        "slots": slots,
        "slot_status_counts": counts,
        "relationship_wall_source_found": wall is not None,
        "snapshot_inventory_source_found": snapshots is not None,
        "wall_values_verified": False,
        "snapshot_currentness_verified": False,
        "r_s_band_parity_verified": False,
        "calibration_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": "A wall or snapshot source is not a live R/S measurement, calibrated relationship state, selected action, or authoritative wall writeback.",
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_relational_wall_or_snapshots": False,
            "mutates_evidence": False,
            "mutates_consent_or_gates": False,
            "executes_wall_calibration_or_replay": False,
            "infers_counterpart_private_state": False,
            "fabricates_measurement_or_receipt": False,
        },
    }
