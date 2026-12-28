"""CAP-269: decode supplied Telegram unread badge UI observations offline.

Unread counters are scoped to the observing account and capture, never another
person's read state, attention, intent or behavior. No collection or state writes.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

SCHEMA = "MSC-TELEGRAM-UNREAD-COUNTER-1.0"


def decode_unread_counter(observation: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(observation, dict):
        raise ValueError("Unread counter observation must be an object")
    allowed = {"ui_signal", "chat_ref", "observer_account_ref", "source_ref",
               "observed_at", "era", "visible_count", "count_visibility"}
    if set(observation) - allowed:
        raise ValueError("unsupported unread counter fields")

    def text(key):
        value = observation.get(key)
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip() or len(value) > 300:
            raise ValueError("invalid unread counter " + key)
        return value

    signal = text("ui_signal")
    if signal not in (None, "gray_numbered_circle", "blue_numbered_circle",
                      "numbered_circle_color_unresolved"):
        raise ValueError("explicit numbered unread counter signal required")
    chat = text("chat_ref")
    observer = text("observer_account_ref")
    source = text("source_ref")
    observed = text("observed_at")
    era = text("era") or "unknown"
    if era not in ("historical", "current", "unknown"):
        raise ValueError("invalid unread counter era")
    if observed is not None:
        try:
            parsed = datetime.fromisoformat(observed.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("invalid unread counter timestamp") from exc
        if parsed.utcoffset() is None:
            raise ValueError("unread counter timestamp requires explicit offset")

    visibility = text("count_visibility") or "unknown"
    if visibility not in ("complete", "truncated", "obscured", "unknown"):
        raise ValueError("invalid unread count visibility")
    raw = text("visible_count")
    if signal is None and (raw is not None or visibility != "unknown"):
        raise ValueError("unread count requires explicit badge signal")
    exact_count = None
    if visibility == "complete":
        if raw is None or not raw.isascii() or not raw.isdecimal() or len(raw) > 12:
            raise ValueError("complete unread badge requires visible positive integer")
        exact_count = int(raw)
        if exact_count <= 0:
            raise ValueError("complete unread badge requires visible positive integer")
    bound = bool(signal and chat and observer and source)
    muted = {"gray_numbered_circle": True, "blue_numbered_circle": False}.get(signal)
    return {
        "schema": SCHEMA, "platform": "telegram", "source_capability": "CAP-269",
        "state": "BOUND_UNREAD_COUNTER_CONTEXT" if bound else
                 "UNBOUND_UNREAD_SIGNAL" if signal else "UNKNOWN",
        "ui_signal": signal,
        "chat_ref": chat if bound else None,
        "observer_account_ref": observer if bound else None,
        "source_ref": source if bound else None,
        "observed_at": observed if bound else None,
        "era": era,
        "visible_count": raw if bound else None,
        "count_visibility": visibility if bound else "unknown",
        "unread_count": exact_count if bound else None,
        "muted_in_observer_account": muted if bound else None,
        "badge_observed": True if bound else None,
        "zero_unread_established": False,
        "count_reconstructed": False,
        "context_only": True, "account_ui_metadata": True,
        "proves_specific_message_seen": False, "proves_other_person_attention": False,
        "proves_intent": False, "proves_consent": False,
        "source_authenticity_verified": False, "source_tier_promoted": False,
        "live_runtime_eligible": False, "moves_relational_state": False,
        "moves_wall_state": False, "moves_gate_state": False,
        "moves_calibration_state": False,
    }
