"""CAP-291: offline deduplication of explicitly declared payload provenance.

Counts content units, not interpersonal behavior or relationship magnitude.
No text/media matching, event-window inference, source collection or writes.
"""
import re

SCHEMA = "MSC-MIRRORED-PAYLOAD-INVENTORY-1.0"
AUDIENCE_SCOPES = frozenset({"public", "restricted", "unknown"})


def _audience_routing(placements):
    """Describe declared routing, never audience membership or private intent."""
    scopes = {item["declared_audience_scope"] for item in placements}
    if {"public", "restricted"} <= scopes:
        status = "public_and_restricted_placements_declared"
    elif "restricted" in scopes:
        status = "restricted_placement_declared_other_coverage_unresolved"
    elif "public" in scopes:
        status = "public_placement_declared_other_coverage_unresolved"
    else:
        status = "audience_scope_unresolved"
    return {
        "status": status,
        "scope": "supplied_placements_only",
        "exclusive_distribution_established": False,
        "special_disclosure_established": False,
        "recipient_exposure_established": False,
        "intent_inferred": False,
        "relational_credit_authorized": False,
    }


def inventory_mirrored_payloads(records):
    """Group a bounded manifest by caller-declared event and payload digest.

    Every placement retains its own source provenance. An identical digest
    in a different declared event is not automatically a duplicate. Missing
    grouping data remains unresolved and contributes no verified unit.
    """
    required = ("placement_id", "channel_ref", "source_ref",
                "source_revision_id", "evidence_unit_id", "source_tier")
    seen = set()
    groups = {}
    unresolved = []
    for row in records:
        if not isinstance(row, dict) or any(
                not isinstance(row.get(key), str) or not row[key].strip()
                for key in required):
            raise ValueError("explicit placement provenance required")
        placement_id = row["placement_id"]
        if placement_id in seen:
            raise ValueError("duplicate placement_id")
        seen.add(placement_id)
        event_ref = row.get("declared_event_ref")
        digest = row.get("payload_sha256")
        placement = {key: row[key] for key in required}
        scope = row.get("declared_audience_scope")
        placement["declared_audience_scope"] = (
            scope if isinstance(scope, str) and scope in AUDIENCE_SCOPES
            else "unknown"
        )
        if (not isinstance(event_ref, str) or not event_ref.strip()
                or not isinstance(digest, str)
                or re.fullmatch(r"[0-9a-f]{64}", digest) is None):
            unresolved.append(placement)
            continue
        groups.setdefault((event_ref, digest), []).append(placement)
    units = [
        {"declared_event_ref": event_ref, "payload_sha256": digest,
         "placements": sorted(groups[(event_ref, digest)],
                              key=lambda item: item["placement_id"]),
         "content_unit_count": 1,
         "audience_routing": _audience_routing(groups[(event_ref, digest)])}
        for event_ref, digest in sorted(groups)
    ]
    return {
        "schema": SCHEMA,
        "content_units": units,
        "content_unit_count": len(units),
        "placement_count": len(seen),
        "unresolved_placements": sorted(unresolved,
                                       key=lambda item: item["placement_id"]),
        "scope": "supplied_manifest_only",
        "source_authenticity_verified": False,
        "independence_certified": False,
        "relational_credit_authorized": False,
        "state_mutation_allowed": False,
    }
