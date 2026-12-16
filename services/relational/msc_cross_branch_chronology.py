"""CAP-283: offline chronology of explicitly supplied source event manifests.

Temporal ordering is not evidence of a reply, relationship, or causal link.
No source discovery, text analysis, identity inference, storage or runtime calls.
"""
from datetime import datetime, timezone


SCHEMA = "MSC-HISTORIAN-CROSS-BRANCH-CHRONOLOGY-1.0"


def _instant(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return None
        return parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def build_cross_branch_chronology(events, *, knowledge_cutoff):
    """Return only chronology for an explicitly selected, authorized manifest.

    Each event must declare its own branch, source revision and evidence unit.
    Exact timing requires an explicit boolean timing_exact and an aware time.
    Unknown availability is excluded rather than assumed. Equal timestamps
    share one group; sorted IDs within that group are display order only.
    """
    cutoff = _instant(knowledge_cutoff)
    if cutoff is None:
        raise ValueError("aware knowledge_cutoff required")
    fields = ("event_id", "chat_branch", "source_ref", "source_revision_id",
              "evidence_unit_id", "source_tier")
    seen = set()
    grouped = {}
    unresolved = []
    excluded = 0
    for event in events:
        if not isinstance(event, dict) or any(
            not isinstance(event.get(key), str) or not event[key].strip()
            for key in fields
        ):
            raise ValueError("explicit source and branch identity required")
        event_id = event["event_id"]
        if event_id in seen:
            raise ValueError("duplicate event_id")
        seen.add(event_id)
        available = _instant(event.get("available_to_engine_at"))
        if available is None or available > cutoff:
            excluded += 1
            continue
        original = event.get("event_time")
        instant = _instant(original) if event.get("timing_exact") is True else None
        # A known future occurrence must not enter the as-of chronology.
        if instant is not None and instant > cutoff:
            excluded += 1
            continue
        node = {key: event[key] for key in fields}
        node.update(event_time=original if isinstance(original, str) else None,
                    available_to_engine_at=event["available_to_engine_at"],
                    timing_exact=instant is not None)
        if instant is None:
            unresolved.append(node)
        else:
            grouped.setdefault(instant, []).append(node)
    groups = [
        {"instant_utc": instant.isoformat(),
         "events": sorted(grouped[instant], key=lambda node: node["event_id"])}
        for instant in sorted(grouped)
    ]
    return {
        "schema": SCHEMA,
        "knowledge_cutoff": cutoff.isoformat(),
        "groups": groups,
        "edges": [
            {"from_group": index, "to_group": index + 1,
             "kind": "strict_temporal_precedence_only"}
            for index in range(len(groups) - 1)
        ],
        "unresolved_events": sorted(unresolved, key=lambda node: node["event_id"]),
        "excluded_count": excluded,
        "coverage": "supplied_manifest_only",
        "state_mutation_allowed": False,
        "interpretation_authority": False,
    }
