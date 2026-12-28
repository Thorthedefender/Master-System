"""CAP-268: capture-scoped, folder-specific chat pin UI metadata.

Offline decoding of supplied observations only; no account access, collection,
identity matching, inferred relationship meaning, or state writes.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

SCHEMA = "MSC-TELEGRAM-PINNED-CHAT-1.0"


def decode_pinned_chat(observation: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(observation, dict):
        raise ValueError("Chat pin observation must be an object")
    allowed = {"ui_signal", "chat_ref", "observer_account_ref", "source_ref",
               "viewed_folder_ref", "observed_at", "era", "reported_context"}
    if set(observation) - allowed:
        raise ValueError("unsupported chat pin fields")

    def text(key):
        value = observation.get(key)
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip() or len(value) > 300:
            raise ValueError("invalid chat pin " + key)
        return value

    signal = text("ui_signal")
    if signal not in (None, "pin_icon_beside_chat_time"):
        raise ValueError("explicit chat pin icon signal required")
    chat = text("chat_ref")
    observer = text("observer_account_ref")
    source = text("source_ref")
    folder = text("viewed_folder_ref")
    observed = text("observed_at")
    report = text("reported_context")
    era = text("era") or "unknown"
    if era not in ("historical", "current", "unknown"):
        raise ValueError("invalid chat pin era")
    if observed is not None:
        try:
            parsed = datetime.fromisoformat(observed.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("invalid chat pin timestamp") from exc
        if parsed.utcoffset() is None:
            raise ValueError("chat pin timestamp requires explicit offset")
    # A report cannot be used to fill an omitted folder, source, or icon.
    bound = bool(signal and chat and observer and source and folder)
    return {
        "schema": SCHEMA, "platform": "telegram", "source_capability": "CAP-268",
        "state": "BOUND_FOLDER_PIN_CONTEXT" if bound else
                 "UNBOUND_PIN_SIGNAL" if signal else "UNKNOWN",
        "ui_signal": signal,
        "chat_ref": chat if bound else None,
        "observer_account_ref": observer if bound else None,
        "source_ref": source if bound else None,
        "viewed_folder_ref": folder if bound else None,
        "observed_at": observed if bound else None,
        "era": era,
        "pinned_in_viewed_folder": True if bound else None,
        "pinned_in_other_folders": None,
        "unpinned_established": False,
        "pin_rank": None,
        "reported_context": report,
        "reported_context_source": "user_report" if report is not None else None,
        "reported_context_screenshot_verified": False,
        "reported_context_establishes_pin": False,
        "context_only": True, "organizational_metadata": True,
        "proves_specific_message_seen": False, "proves_intent": False,
        "proves_consent": False, "source_authenticity_verified": False,
        "source_tier_promoted": False, "live_runtime_eligible": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
    }
