"""CAP-265: isolated decoding of explicitly supplied own-Story reactions.

No collection, account access, identity matching, relationship scoring or native
evidence writes. Output represents source declarations only, not authentication.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

SCHEMA = "MSC-TELEGRAM-STORY-REACTION-1.0"


def decode_story_reaction_telemetry(observation: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(observation, dict):
        raise ValueError("Story reaction observation must be an object")
    allowed = {"ui_signal", "story_ref", "owner_account_ref", "observer_account_ref",
               "source_ref", "posted_at", "observed_at", "total_reaction_count",
               "reaction_records", "era"}
    if set(observation) - allowed:
        raise ValueError("unsupported Story reaction fields; viewing is separate")

    def label(row, key):
        value = row.get(key)
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip() or len(value) > 300:
            raise ValueError("invalid Story reaction " + key)
        return value.strip()

    def clock(row, key):
        raw = label(row, key)
        if raw is None:
            return None, None
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("invalid Story reaction timestamp") from exc
        if parsed.utcoffset() is None:
            raise ValueError("Story reaction timestamp requires explicit offset")
        return raw, parsed

    signal = label(observation, "ui_signal")
    if signal not in (None, "own_story_reaction_panel"):
        raise ValueError("explicit own Story reaction panel required")
    owner = label(observation, "owner_account_ref")
    observer = label(observation, "observer_account_ref")
    story = label(observation, "story_ref")
    source = label(observation, "source_ref")
    era = label(observation, "era") or "unknown"
    if era not in ("historical", "current", "unknown"):
        raise ValueError("invalid Story reaction era")
    posted, posted_clock = clock(observation, "posted_at")
    observed, observed_clock = clock(observation, "observed_at")
    if posted_clock and observed_clock and posted_clock > observed_clock:
        raise ValueError("Story posted after capture")
    count = observation.get("total_reaction_count")
    if count is not None and (type(count) is not int or count < 0):
        raise ValueError("Story reaction count must be a nonnegative integer")
    raw_rows = observation.get("reaction_records")
    if raw_rows is not None and (not isinstance(raw_rows, list) or len(raw_rows) > 10000):
        raise ValueError("Story reaction records must be a bounded list")
    if signal is None and (count is not None or raw_rows is not None):
        raise ValueError("reaction details require explicit reaction panel")
    if owner and observer and owner != observer:
        raise ValueError("reaction panel must be from the Story owner's account")
    bound = bool(signal and owner and observer and story and source)
    rows = []
    seen = set()
    for row in raw_rows or []:
        if not isinstance(row, dict) or set(row) - {"reaction_ref", "reactor_ref", "reaction_label", "reacted_at"}:
            raise ValueError("invalid Story reaction entry; viewing is separate")
        ref = label(row, "reaction_ref")
        reactor = label(row, "reactor_ref")
        reaction = label(row, "reaction_label")
        if not ref or ref in seen or not reaction:
            raise ValueError("unique source reaction reference and label required")
        seen.add(ref)
        reacted, reacted_clock = clock(row, "reacted_at")
        if reacted_clock and ((posted_clock and reacted_clock < posted_clock) or
                              (observed_clock and reacted_clock > observed_clock)):
            raise ValueError("Story reaction outside supplied chronology")
        rows.append({"reaction_ref": ref, "reactor_ref": reactor,
                     "reaction_label": reaction, "reacted_at": reacted,
                     "reaction_time_precision": "source_clock_with_offset" if reacted else "unknown"})
    if count is not None and len(rows) > count:
        raise ValueError("visible reaction entries exceed total count")
    return {
        "schema": SCHEMA, "platform": "telegram", "source_capability": "CAP-265",
        "state": "SOURCE_REACTION_TELEMETRY" if bound else
                 "UNBOUND_REACTION_SIGNAL" if signal else "UNKNOWN",
        "story_ref": story, "owner_account_ref": owner, "source_ref": source,
        "posted_at": posted if bound else None, "observed_at": observed if bound else None,
        "era": era, "total_reaction_count": count if bound else None,
        "reaction_records": rows if bound and raw_rows is not None else None,
        "reaction_list_complete": None, "non_reaction_established": False,
        "story_viewed": None, "creates_authenticated_view_receipt": False,
        "engagement_context_required": True, "relational_meaning_inferred": False,
        "source_authenticity_verified": False, "source_tier_promoted": False,
        "source_tier_requires_independent_assignment": True,
        "creates_authenticated_reaction_receipt": False,
        "context_only": True, "live_runtime_eligible": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
        "intent_inferred": False, "consent_inferred": False,
    }
