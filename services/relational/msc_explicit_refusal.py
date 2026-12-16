"""CAP-277: explicit refusal, without inferred motives or permission.

Anonymous, caller-declared categories only. A refusal stands as expressed;
missing or ambiguous information never authorizes proceeding or retrying.
"""
from __future__ import annotations

SCHEMA = "MSC-EXPLICIT-REFUSAL-1.0"
_ALLOWED = ("explicit_unwilling", "declined_cause_unresolved", "unknown")


def classify_explicit_refusal(observation: dict) -> dict:
    if not isinstance(observation, dict):
        raise ValueError("refusal must be an object")
    if set(observation) - {"refusal_declaration"}:
        raise ValueError("only an explicit anonymous refusal category accepted")
    category = observation.get("refusal_declaration")
    if category is None:
        category = "unknown"
    if not isinstance(category, str) or category not in _ALLOWED:
        raise ValueError("invalid refusal declaration category")
    explicit = category == "explicit_unwilling"
    declined = category != "unknown"
    return {
        "schema": SCHEMA, "source_capability": "CAP-277",
        "refusal_declaration": category,
        "classification": (
            "no_unwilling" if explicit else
            "no_cause_unresolved" if declined else "unknown"
        ),
        "immediate_outcome": "declined" if declined else "unknown",
        "expressed_willingness": "closed" if explicit else "unknown",
        "physical_availability": "unknown",
        "future_willingness": "unknown",
        "constraint_cause": "unknown",
        "explicit_refusal": explicit,
        "declarations_only": True,
        "identity_bound": False, "source_authenticity_verified": False,
        "underlying_willingness_inferred": False,
        "consent_inferred": False, "permission_to_proceed": False,
        "permission_to_retry": False, "refusal_overridden": False,
        "source_tier_promoted": False, "context_only": True,
        "live_runtime_eligible": False, "eligible_for_relational_evidence": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
    }
