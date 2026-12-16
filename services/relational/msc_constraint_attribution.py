"""CAP-279: distinguish a declared constraint from an observer's assumption.

Anonymous source-category labels only. No private circumstances, names,
behavioral inference, verification of claims, or permission to act.
"""
from __future__ import annotations

SCHEMA = "MSC-CONSTRAINT-ATTRIBUTION-1.0"
_ALLOWED = ("self_disclosed", "observer_assumption", "unknown")


def classify_constraint_attribution(observation: dict) -> dict:
    if not isinstance(observation, dict):
        raise ValueError("constraint attribution must be an object")
    if set(observation) - {"attribution"}:
        raise ValueError("only an anonymous attribution category accepted")
    attribution = observation.get("attribution")
    if attribution is None:
        attribution = "unknown"
    if not isinstance(attribution, str) or attribution not in _ALLOWED:
        raise ValueError("invalid constraint attribution category")
    return {
        "schema": SCHEMA, "source_capability": "CAP-279",
        "attribution": attribution,
        "classification": {
            "self_disclosed": "observed_disclosed",
            "observer_assumption": "observer_derived_unverified",
            "unknown": "not_established",
        }[attribution],
        "disclosure_declared": attribution == "self_disclosed",
        "observer_assumption_declared": attribution == "observer_assumption",
        "constraint_verified": False, "causality_established": False,
        "constraint_details_retained": False,
        "availability": "unknown", "willingness": "unknown",
        "identity_bound": False, "source_authenticity_verified": False,
        "underlying_willingness_inferred": False, "consent_inferred": False,
        "permission_to_proceed": False, "permission_to_retry": False,
        "source_tier_promoted": False, "context_only": True,
        "live_runtime_eligible": False, "eligible_for_relational_evidence": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
    }
