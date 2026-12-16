"""CAP-276: bounded explicit deferment category, not inferred willingness.

Only anonymous declared categories are accepted. A deferment is not consent,
a promise, or an authorization to retry. No behavioral or historical inputs.
"""
from __future__ import annotations

SCHEMA = "MSC-EXPLICIT-DEFERMENT-1.0"
_ALLOWED = ("explicit_not_now", "explicit_yes_later", "unknown")


def classify_explicit_deferment(observation: dict) -> dict:
    if not isinstance(observation, dict):
        raise ValueError("deferment must be an object")
    if set(observation) - {"deferment_declaration"}:
        raise ValueError("only an explicit anonymous deferment category accepted")
    category = observation.get("deferment_declaration")
    if category is None:
        category = "unknown"
    if not isinstance(category, str) or category not in _ALLOWED:
        raise ValueError("invalid deferment declaration category")
    deferred = category != "unknown"
    return {
        "schema": SCHEMA, "source_capability": "CAP-276",
        "deferment_declaration": category,
        "classification": (
            "explicit_deferred_yes" if category == "explicit_yes_later" else
            "deferred_unresolved" if deferred else "unknown"
        ),
        "immediate_availability": "closed" if deferred else "unknown",
        "future_willingness": "unknown",
        "future_availability": "unknown",
        "constraint_cause": "unknown",
        "declarations_only": True,
        "identity_bound": False, "source_authenticity_verified": False,
        "underlying_willingness_inferred": False,
        "consent_inferred": False, "permission_to_proceed": False,
        "permission_to_retry": False, "future_commitment_established": False,
        "later_followthrough_reclassified": False,
        "source_tier_promoted": False, "context_only": True,
        "live_runtime_eligible": False, "eligible_for_relational_evidence": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
    }
