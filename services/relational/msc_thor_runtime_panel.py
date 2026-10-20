"""CAP-219 Thor Runtime: bounded read-only source availability.

The Learning Thor dashboard enumerates THOR_RUNTIME, but its recovered schema
does not authorize synthesizing a Thor activation/regulation state, a heartbeat,
or an executed runtime receipt from the presence of a source object.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-THOR-RUNTIME-PANEL-1.0"
ERROR = "MSC-THOR-RUNTIME-219"
SOURCE_FIELD = "thor_runtime"
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_thor_runtime_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Inspect only an already-verified single relation; never run Thor."""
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
    source = state.get(SOURCE_FIELD) if relation_id else None
    if source is not None and not isinstance(source, dict):
        raise ValueError(ERROR + ": thor_runtime source must be an object")
    present = source is not None
    empty = present and not source
    slot_status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                   else "NO_OP" if empty else "PARTIAL")
    slots = [{
        "field_id": SOURCE_FIELD,
        "status": slot_status,
        "source_present": present,
        "source_key": SOURCE_FIELD if present else None,
        "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
        "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
        "record_count": len(source) if present else None,
        "value": None,
        "promoted_to_evidence": False,
        "completeness_verified": False,
    }]
    counts = {status: sum(slot["status"] == status for slot in slots) for status in STATUSES}
    panel_status = ("NO_OP" if relation_id is None else
                    "PARTIAL" if counts["PARTIAL"] else "UNKNOWN")
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-219",
        "audit_unit": "LT-AUDIT-MIG-219",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": panel_status,
        "slot_count": len(slots),
        "slots": slots,
        "slot_status_counts": counts,
        "thor_runtime_source_found": present,
        "source_runtime_receipt_verified": False,
        "thor_state_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": "Source availability does not verify Thor activation, regulation, execution, or an authoritative state.",
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_thor_or_runtime": False,
            "mutates_evidence": False,
            "mutates_live_or_master_wall": False,
            "mutates_consent_or_gates": False,
            "executes_growth_or_behavior": False,
            "fabricates_thor_state_or_receipt": False,
        },
    }
