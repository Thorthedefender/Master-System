"""CAP-264: decode explicitly supplied, owner-authorized Story viewer records.

Offline only. No Telegram access, collection, identity matching, or relationship
inference. A missing entry is not evidence of non-viewing. Reaction decoding is
reserved for CAP-265. Output is a source declaration, not an authenticated receipt.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

SCHEMA = "MSC-TELEGRAM-STORY-VIEWER-1.0"


def decode_story_viewer_telemetry(observation: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(observation, dict):
        raise ValueError("Story viewer observation must be an object")
    allowed = {"ui_signal", "story_ref", "owner_account_ref", "observer_account_ref",
               "source_ref", "posted_at", "observed_at", "total_view_count",
               "viewer_records", "era"}
    if set(observation) - allowed:
        raise ValueError("unsupported Story viewer fields; reactions are separate")

    def label(row, key):
        value = row.get(key)
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip() or len(value) > 300:
            raise ValueError("invalid Story viewer " + key)
        return value.strip()

    def clock(row, key):
        raw = label(row, key)
        if raw is None:
            return None, None
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("invalid Story viewer timestamp") from exc
        if parsed.utcoffset() is None:
            raise ValueError("Story viewer timestamp requires explicit offset")
        return raw, parsed

    signal = label(observation, "ui_signal")
    if signal not in (None, "own_story_viewer_panel"):
        raise ValueError("explicit own Story viewer panel required")
    owner = label(observation, "owner_account_ref")
    observer = label(observation, "observer_account_ref")
    story = label(observation, "story_ref")
    source = label(observation, "source_ref")
    era = label(observation, "era") or "unknown"
    if era not in ("historical", "current", "unknown"):
        raise ValueError("invalid Story viewer era")
    posted, posted_clock = clock(observation, "posted_at")
    observed, observed_clock = clock(observation, "observed_at")
    if posted_clock and observed_clock and posted_clock > observed_clock:
        raise ValueError("Story posted after capture")
    count = observation.get("total_view_count")
    if count is not None and (type(count) is not int or count < 0):
        raise ValueError("Story view count must be a nonnegative integer")
    raw_rows = observation.get("viewer_records")
    if raw_rows is not None and (not isinstance(raw_rows, list) or len(raw_rows) > 10000):
        raise ValueError("Story viewer records must be a bounded list")
    if signal is None and (count is not None or raw_rows is not None):
        raise ValueError("viewer details require explicit viewer panel")
    if owner and observer and owner != observer:
        raise ValueError("viewer panel must be from the Story owner's account")
    bound = bool(signal and owner and observer and story and source)
    rows = []
    seen = set()
    for row in raw_rows or []:
        if not isinstance(row, dict) or set(row) - {"viewer_ref", "viewed_at"}:
            raise ValueError("invalid Story viewer entry; reactions are separate")
        viewer = label(row, "viewer_ref")
        if not viewer or viewer in seen:
            raise ValueError("Story viewer reference missing or duplicated")
        seen.add(viewer)
        viewed, viewed_clock = clock(row, "viewed_at")
        if viewed_clock and ((posted_clock and viewed_clock < posted_clock) or
                             (observed_clock and viewed_clock > observed_clock)):
            raise ValueError("Story view outside supplied chronology")
        rows.append({"viewer_ref": viewer, "viewed_at": viewed,
                     "view_time_precision": "source_clock_with_offset" if viewed else "unknown"})
    if count is not None and len(rows) > count:
        raise ValueError("visible viewer entries exceed total count")
    return {
        "schema": SCHEMA, "platform": "telegram", "source_capability": "CAP-264",
        "state": "SOURCE_VIEWER_TELEMETRY" if bound else
                 "UNBOUND_VIEWER_SIGNAL" if signal else "UNKNOWN",
        "story_ref": story, "owner_account_ref": owner, "source_ref": source,
        "posted_at": posted if bound else None, "observed_at": observed if bound else None,
        "era": era, "total_view_count": count if bound else None,
        "viewer_records": rows if bound and raw_rows is not None else None,
        "viewer_list_complete": None, "non_viewing_established": False,
        "story_reacted": None, "creates_reaction_receipt": False,
        "source_authenticity_verified": False, "source_tier_promoted": False,
        "source_tier_requires_independent_assignment": True,
        "creates_authenticated_view_receipt": False,
        "context_only": True, "live_runtime_eligible": False,
        "moves_relational_state": False, "moves_wall_state": False,
        "moves_gate_state": False, "moves_calibration_state": False,
        "intent_inferred": False, "consent_inferred": False,
    }
