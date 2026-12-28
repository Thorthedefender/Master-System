"""CAP-272: anonymous, offline exact-status category only.

Accepts an already classified UI role, never a person's status text, time,
identity, capture, or history. This is not a last-seen tracking facility.
"""
from __future__ import annotations

SCHEMA = "MSC-TELEGRAM-EXACT-STATUS-CATEGORY-1.0"


def decode_exact_status_category(observation: dict) -> dict:
    if not isinstance(observation, dict):
        raise ValueError("exact status category must be an object")
    if set(observation) - {"ui_signal"}:
        raise ValueError("anonymous category accepts only a UI signal")
    signal = observation.get("ui_signal")
    if signal is not None and (not isinstance(signal, str) or signal not in (
            "explicit_exact_status", "obscured_status")):
        raise ValueError("unrecognized exact status signal")
    visible = signal == "explicit_exact_status"
    return {
        "schema": SCHEMA, "platform": "telegram", "source_capability": "CAP-272",
        "state": "LAST_SEEN_EXACT" if visible else "PRESENCE_UNKNOWN",
        "exact_status_category_visible": True if visible else None,
        "last_seen_at": None, "timestamp_retained": False,
        "currently_online": None, "offline_established": False,
        "identity_bound": False, "source_authenticity_verified": False,
        "source_tier_promoted": False, "context_only": True,
        "live_runtime_eligible": False, "eligible_for_relational_evidence": False,
        "proves_specific_message_seen": False, "creates_message_seen_at": False,
        "proves_reply": False, "proves_intent": False, "proves_consent": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
    }
