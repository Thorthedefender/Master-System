"""CAP-271: anonymous, offline ONLINE_NOW UI-state classification.

Classifies a single supplied UI observation, not a person or account. No
collection, identity fields, history, polling, live status or behavioral use.
"""
from __future__ import annotations

SCHEMA = "MSC-TELEGRAM-ONLINE-SNAPSHOT-1.0"


def decode_online_snapshot(observation: dict) -> dict:
    if not isinstance(observation, dict):
        raise ValueError("online snapshot must be an object")
    if set(observation) - {"ui_signal"}:
        raise ValueError("anonymous online snapshot accepts only a UI signal")
    signal = observation.get("ui_signal")
    if signal is not None and (not isinstance(signal, str) or signal not in (
            "blue_online_dot", "explicit_online_status", "obscured_status")):
        raise ValueError("unrecognized online snapshot signal")
    visible = signal in ("blue_online_dot", "explicit_online_status")
    return {
        "schema": SCHEMA, "platform": "telegram", "source_capability": "CAP-271",
        "state": "ONLINE_NOW" if visible else "PRESENCE_UNKNOWN",
        "precision": "screenshot_time" if visible else "unknown",
        "online_at_source_capture": True if visible else None,
        "offline_established": False,
        "currently_online": None,
        "last_seen_at": None,
        "capture_scoped": True, "identity_bound": False,
        "source_authenticity_verified": False, "source_tier_promoted": False,
        "context_only": True, "live_runtime_eligible": False,
        "proves_specific_message_seen": False, "creates_message_seen_at": False,
        "proves_reply": False, "proves_intent": False, "proves_consent": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
    }
