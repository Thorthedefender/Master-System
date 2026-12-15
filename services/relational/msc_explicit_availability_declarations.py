"""CAP-275: independent explicit declaration axes, not a behavioral decoder.

Only predefined anonymous declaration categories are accepted. Neither axis
is inferred from the other, nonresponse, activity, or later behavior.
"""
from __future__ import annotations

SCHEMA = "MSC-EXPLICIT-AVAILABILITY-DECLARATIONS-1.0"
_ALLOWED = ("declared_yes", "declared_no", "unknown")


def classify_explicit_declarations(observation: dict) -> dict:
    if not isinstance(observation, dict):
        raise ValueError("declarations must be an object")
    if set(observation) - {"availability_declaration", "willingness_declaration"}:
        raise ValueError("only independent explicit declaration categories accepted")
    def category(key):
        value = observation.get(key)
        if value is None:
            return "unknown"
        if not isinstance(value, str) or value not in _ALLOWED:
            raise ValueError("invalid explicit declaration category")
        return value

    availability = category("availability_declaration")
    willingness = category("willingness_declaration")
    return {
        "schema": SCHEMA, "source_capability": "CAP-275",
        "availability_declaration": availability,
        "willingness_declaration": willingness,
        "declarations_only": True,
        "identity_bound": False, "source_authenticity_verified": False,
        "underlying_willingness_inferred": False,
        "consent_inferred": False, "permission_to_proceed": False,
        "later_followthrough_reclassified": False,
        "source_tier_promoted": False, "context_only": True,
        "live_runtime_eligible": False, "eligible_for_relational_evidence": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
    }
