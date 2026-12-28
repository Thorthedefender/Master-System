"""CAP-220 Observable Counterpart: source-bound, read-only audit panel.

GE_Dashboard_Schema.json names ELLIE_OBSERVABLE_CONTEXT, but source presence
does not establish a counterpart's private thoughts, intent, consent, choices
or current internal state. Only an already-verified relation snapshot may be
inspected. No source payload is returned to the UI.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-OBSERVABLE-COUNTERPART-PANEL-1.0"
ERROR = "MSC-OBSERVABLE-COUNTERPART-220"
SOURCE_FIELD = "counterpart_observable_context"
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_observable_counterpart_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit bounded source availability; never infer counterpart private state."""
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
        raise ValueError(ERROR + ": counterpart observable source must be an object")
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
        "source_capability": "CAP-220",
        "audit_unit": "LT-AUDIT-MIG-220",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": panel_status,
        "slot_count": 1,
        "slots": slots,
        "slot_status_counts": counts,
        "counterpart_observable_source_found": present,
        "direct_observation_verified": False,
        "counterpart_private_state_verified": False,
        "identity_binding_verified": False,
        "consent_or_intent_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": "Availability of an observable source does not prove identity, private intent, consent, selection, or a verified counterpart observation.",
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_counterpart_or_runtime": False,
            "mutates_evidence": False,
            "mutates_live_or_master_wall": False,
            "mutates_consent_or_gates": False,
            "infers_private_state_or_intent": False,
            "conflates_person_or_role_aliases": False,
            "fabricates_observation_or_receipt": False,
        },
    }
