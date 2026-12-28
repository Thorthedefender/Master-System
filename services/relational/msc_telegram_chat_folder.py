"""CAP-267: offline decode of explicitly supplied chat folder labels.

Organizational metadata only. No account access, collection, identity matching,
message exposure inference, behavioral scoring or state writes.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

SCHEMA = "MSC-TELEGRAM-CHAT-FOLDER-MEMBERSHIP-1.0"


def decode_chat_folder_membership(observation: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(observation, dict):
        raise ValueError("Chat folder observation must be an object")
    allowed = {"ui_signal", "chat_ref", "observer_account_ref", "source_ref",
               "observed_at", "era", "folder_labels"}
    if set(observation) - allowed:
        raise ValueError("unsupported chat folder fields")

    def text(row, key):
        value = row.get(key)
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip() or len(value) > 300:
            raise ValueError("invalid chat folder " + key)
        return value

    signal = text(observation, "ui_signal")
    if signal not in (None, "visible_chat_folder_labels"):
        raise ValueError("explicit chat folder label signal required")
    chat = text(observation, "chat_ref")
    observer = text(observation, "observer_account_ref")
    source = text(observation, "source_ref")
    observed = text(observation, "observed_at")
    if observed is not None:
        try:
            parsed = datetime.fromisoformat(observed.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("invalid chat folder timestamp") from exc
        if parsed.utcoffset() is None:
            raise ValueError("chat folder timestamp requires explicit offset")
    era = text(observation, "era") or "unknown"
    if era not in ("historical", "current", "unknown"):
        raise ValueError("invalid chat folder era")
    raw_labels = observation.get("folder_labels")
    if raw_labels is not None and (not isinstance(raw_labels, list) or len(raw_labels) > 500):
        raise ValueError("folder labels must be a bounded list")
    if signal is None and raw_labels is not None:
        raise ValueError("folder labels require an explicit UI signal")
    bound = bool(signal and chat and observer and source)
    entries = []
    memberships = []
    seen = set()
    for row in raw_labels or []:
        if not isinstance(row, dict) or set(row) - {"label", "visibility"}:
            raise ValueError("invalid chat folder label entry")
        label = text(row, "label")
        visibility = text(row, "visibility")
        if visibility not in ("complete", "truncated", "obscured", "unknown"):
            raise ValueError("explicit folder label visibility required")
        if visibility == "complete" and label is None:
            raise ValueError("complete folder label requires visible text")
        entries.append({"label": label, "visibility": visibility})
        if visibility == "complete" and label not in seen:
            seen.add(label)
            memberships.append(label)
    return {
        "schema": SCHEMA, "platform": "telegram", "source_capability": "CAP-267",
        "state": "BOUND_FOLDER_CONTEXT" if bound else
                 "UNBOUND_FOLDER_SIGNAL" if signal else "UNKNOWN",
        "chat_ref": chat if bound else None,
        "observer_account_ref": observer if bound else None,
        "source_ref": source if bound else None,
        "observed_at": observed if bound else None,
        "era": era,
        "visible_labels": entries if bound and raw_labels is not None else None,
        "observed_memberships": memberships if bound and raw_labels is not None else None,
        "membership_list_complete": None,
        "nonmembership_established": False,
        "folder_labels_reconstructed": False,
        "context_only": True, "organizational_metadata": True,
        "proves_specific_message_seen": False, "proves_intent": False,
        "proves_consent": False, "source_authenticity_verified": False,
        "source_tier_promoted": False, "live_runtime_eligible": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
    }
