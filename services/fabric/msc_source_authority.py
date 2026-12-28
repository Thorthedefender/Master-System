"""PR37-014: native evidence-lane precedence, not authenticated authority.

Only server-selected lane identifiers determine rank. Neither source labels
nor caller-supplied confidence can grant authority. Rank is a review aid;
conflicting claims remain held for explicit adjudication.
"""
from __future__ import annotations

import json
from types import MappingProxyType

SCHEMA = "MSC-SOURCE-AUTHORITY-1.0"
POLICY = MappingProxyType({"runtime_declaration": 40, "world_receipt": 30,
                           "reported_observation": 20, "rule_hypothesis": 10,
                           "legacy_unknown": 0})


def source_descriptor(lane, identity):
    lane = lane if lane in POLICY else "legacy_unknown"
    return {"lane": lane, "identity": str(identity)[:300], "rank": POLICY[lane],
            "source_authenticated": False, "authority_granted": False}


def candidate_identity(candidate):
    meta = candidate.get("authority") or {}
    return (meta.get("lane", "legacy_unknown"), meta.get("identity", candidate.get("source", "")),
            json.dumps(candidate.get("value"), sort_keys=True, separators=(",", ":"), default=str))


def review_order(candidates):
    # A repeated report does not create a new independent source or add confidence.
    unique = {}
    for item in candidates:
        marker = candidate_identity(item)
        if marker not in unique:
            unique[marker] = item
    return sorted(unique.values(), key=lambda item: (
        -POLICY.get((item.get("authority") or {}).get("lane"), 0), candidate_identity(item)))


def authority_report(candidates):
    ordered = review_order(candidates)
    return {"schema": SCHEMA, "policy": dict(POLICY), "distinct_claims": len(ordered),
            "distinct_source_identities": len({candidate_identity(c)[:2] for c in ordered}),
            "review_priority_only": True, "automatic_winner": None,
            "confidence_combined": False, "grants_authority": False}
