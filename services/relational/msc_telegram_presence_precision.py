"""CAP-273: offline anonymous precision vocabulary for a declared UI category.

Precision describes the category of a display, not an authenticated person's
activity. No timestamps, raw status, identities, histories or collection.
"""
from __future__ import annotations

SCHEMA = "MSC-TELEGRAM-PRESENCE-PRECISION-1.0"
_PRECISION = {
    "ONLINE_NOW": ("screenshot_time", "UNKNOWN"),
    "LAST_SEEN_EXACT": ("exact", "EXACT"),
    "LAST_SEEN_COARSE": ("coarse", "COARSE"),
    "PRESENCE_UNKNOWN": ("unknown", "UNKNOWN"),
}


def classify_presence_precision(observation: dict) -> dict:
    if not isinstance(observation, dict):
        raise ValueError("presence precision input must be an object")
    if set(observation) - {"state"}:
        raise ValueError("anonymous precision accepts only a category")
    state = observation.get("state")
    if state is None:
        state = "PRESENCE_UNKNOWN"
    if not isinstance(state, str) or state not in _PRECISION:
        raise ValueError("unrecognized presence category")
    precision, last_seen_precision = _PRECISION[state]
    return {
        "schema": SCHEMA, "platform": "telegram", "source_capability": "CAP-273",
        "state": state, "precision": precision,
        "last_seen_precision": last_seen_precision,
        "precision_describes_display_category_only": True,
        "last_seen_at": None, "observed_at": None,
        "timestamp_retained": False, "timestamp_invented": False,
        "currently_online": None, "offline_established": False,
        "identity_bound": False, "source_authenticity_verified": False,
        "source_tier_promoted": False, "context_only": True,
        "live_runtime_eligible": False, "eligible_for_relational_evidence": False,
        "proves_specific_message_seen": False, "creates_message_seen_at": False,
        "proves_reply": False, "proves_intent": False, "proves_consent": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
    }
