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
    lane = lane if type(lane) is str and lane in POLICY else "legacy_unknown"
    return {"lane": lane, "identity": str(identity)[:300], "rank": POLICY[lane],
            "source_authenticated": False, "authority_granted": False}


def _descriptor(candidate):
    if type(candidate) is not dict:
        raise ValueError("invalid_review_candidate")
    meta=candidate.get("authority")
    if meta is None:
        meta={}
    if type(meta) is not dict:
        raise ValueError("invalid_review_candidate_authority")
    identity=meta.get("identity",candidate.get("source",""))
    if type(identity) is not str or len(identity)>300:
        raise ValueError("invalid_review_source_identity")
    return source_descriptor(meta.get("lane","legacy_unknown"),identity)


def candidate_identity(candidate):
    meta=_descriptor(candidate)
    try:
        value=json.dumps(candidate.get("value"),sort_keys=True,separators=(",",":"),allow_nan=False)
    except (TypeError,ValueError,OverflowError):
        raise ValueError("invalid_review_candidate_value") from None
    return meta["lane"],meta["identity"],value


def review_order(candidates):
    # A repeated report does not create a new independent source or add confidence.
    # Only the canonical non-authorizing descriptor may be returned for review.
    unique={}
    for item in candidates:
        marker=candidate_identity(item)
        if marker not in unique:
            unique[marker]={**item,"authority":_descriptor(item)}
    return sorted(unique.values(),key=lambda item:(
        -item["authority"]["rank"],candidate_identity(item)))


def authority_report(candidates):
    ordered = review_order(candidates)
    return {"schema": SCHEMA, "policy": dict(POLICY), "distinct_claims": len(ordered),
            "distinct_source_identities": len({candidate_identity(c)[:2] for c in ordered}),
            "review_priority_only": True, "automatic_winner": None,
            "confidence_combined": False, "grants_authority": False}
