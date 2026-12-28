"""CAP-222 Boundary/Gate panel: redacted source availability, never gate authority.

GE_Dashboard_Schema.json defines BOUNDARY_AND_GATES, not an instruction to
evaluate, waive, or enforce a gate from a generic dashboard read. The native
Boundary/Consent registry remains the only authority for a gate decision.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-BOUNDARY-GATE-PANEL-1.0"
ERROR = "MSC-BOUNDARY-GATE-222"
SOURCE_FIELD = "active_gates"
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_boundary_gate_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Inspect the source list without deciding consent, authority or gate state."""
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
    if raw is not None and not isinstance(raw, list):
        raise ValueError(ERROR + ": active_gates source must be a list")
    if raw is not None:
        for gate in raw:
            if not isinstance(gate, dict):
                raise ValueError(ERROR + ": active_gates entries must be objects")
            # Legacy source fixtures sometimes omit per-entry relation scope.
            # The top-level verified relation still scopes the list, but missing
            # per-entry scope can never authorize a gate or consent claim.
            if "relation_id" in gate and gate["relation_id"] != relation_id:
                raise ValueError(ERROR + ": cross-relation gate source rejected")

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
        "record_count": len(raw) if present else None,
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
        "source_capability": "CAP-222",
        "audit_unit": "LT-AUDIT-MIG-222",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": panel_status,
        "slot_count": 1,
        "slots": [slot],
        "slot_status_counts": counts,
        "gate_source_found": present,
        "all_gate_entries_relation_verified": (
            bool(raw) and all(gate.get("relation_id") == relation_id for gate in raw)
        ) if present else False,
        "effective_gate_state_verified": False,
        "consent_verified": False,
        "boundary_registry_readback_verified": False,
        "gate_authority_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Source availability or an empty active_gates list does not establish "
            "permission, consent, no active restrictions, a passed boundary, or an executed gate decision."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_gate_or_boundary_state": False,
            "mutates_consent_or_identity": False,
            "mutates_evidence_or_relational_wall": False,
            "executes_gate_evaluations": False,
            "overrides_hard_boundary_or_consent": False,
            "fabricates_clearance_or_receipt": False,
        },
    }
