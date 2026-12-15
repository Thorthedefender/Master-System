"""CAP-274: synthetic localization template round-trip only.

Demonstrates separation of literal UI wording from declared semantic role.
No arbitrary status text, actual clock values, identities, captures or history.
"""
from __future__ import annotations

SCHEMA = "MSC-TELEGRAM-STATUS-LOCALIZATION-FIXTURE-1.0"

# Fixed mock resources, not observations. Placeholders are never substituted.
_FIXTURES = {
    "standard_exact": ("Last seen at HH:MM", "LAST_SEEN_EXACT"),
    "custom_exact": ("Last active at HH:MM", "LAST_SEEN_EXACT"),
    "localized_exact": ("Visto a las HH:MM", "LAST_SEEN_EXACT"),
    "standard_coarse": ("Last seen recently", "LAST_SEEN_COARSE"),
    "custom_coarse": ("Around recently", "LAST_SEEN_COARSE"),
    "standard_online": ("Online", "ONLINE_NOW"),
    "missing": (None, "PRESENCE_UNKNOWN"),
}


def status_localization_fixture(observation: dict) -> dict:
    if not isinstance(observation, dict):
        raise ValueError("localization fixture must be an object")
    if set(observation) != {"fixture_id"}:
        raise ValueError("only a predefined synthetic fixture ID is accepted")
    fixture_id = observation["fixture_id"]
    if not isinstance(fixture_id, str) or fixture_id not in _FIXTURES:
        raise ValueError("unknown synthetic localization fixture")
    literal, role = _FIXTURES[fixture_id]
    return {
        "schema": SCHEMA, "platform": "telegram", "source_capability": "CAP-274",
        "fixture_id": fixture_id, "synthetic_only": True,
        "raw_status_text": literal, "state": role,
        "semantic_role_declared_by_fixture": True,
        "real_observation": False, "timestamp_retained": False,
        "last_seen_at": None, "observed_at": None,
        "identity_bound": False, "source_authenticity_verified": False,
        "source_tier_promoted": False, "context_only": True,
        "live_runtime_eligible": False, "eligible_for_relational_evidence": False,
        "proves_specific_message_seen": False, "creates_message_seen_at": False,
        "proves_reply": False, "proves_intent": False, "proves_consent": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
    }
