"""CAP-278: synthetic temporal declaration separation.

Demonstrates immutable earlier records and separate later explicit statements.
No behavior tracking, inferred willingness, or retrospective consent.
"""
from __future__ import annotations

SCHEMA = "MSC-DECLARATION-REVISION-FIXTURE-1.0"
_FIXTURES = {
    "unresolved_then_explicit_later": ("no_cause_unresolved", "explicit_deferred_yes"),
    "refusal_then_new_statement": ("no_unwilling", "explicit_deferred_yes"),
    "unresolved_without_statement": ("no_cause_unresolved", "unknown"),
    "deferment_then_refusal": ("explicit_deferred_yes", "no_unwilling"),
}


def declaration_revision_fixture(observation: dict) -> dict:
    if not isinstance(observation, dict) or set(observation) != {"fixture_id"}:
        raise ValueError("only a predefined synthetic fixture ID accepted")
    fixture = observation["fixture_id"]
    if not isinstance(fixture, str) or fixture not in _FIXTURES:
        raise ValueError("unknown synthetic revision fixture")
    earlier, later = _FIXTURES[fixture]
    return {
        "schema": SCHEMA, "source_capability": "CAP-278",
        "fixture_id": fixture, "synthetic_only": True,
        "earlier_classification": earlier, "later_declaration": later,
        "later_declaration_separate": True,
        "earlier_classification_after": earlier,
        "historical_source_mutated": False, "historical_classification_rewritten": False,
        "refusal_overridden": False, "retrospective_consent_inferred": False,
        "underlying_willingness_inferred": False,
        "permission_to_proceed": False, "permission_to_retry": False,
        "real_observation": False, "identity_bound": False,
        "source_authenticity_verified": False, "source_tier_promoted": False,
        "context_only": True, "live_runtime_eligible": False,
        "eligible_for_relational_evidence": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
    }
