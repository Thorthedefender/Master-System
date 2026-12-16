"""Versioned built-in staging/owner destination contract.

Delivery endpoint configuration remains in the existing owner-managed adapter
registry. A recognized staging route never confers permission to deliver.
"""
from types import MappingProxyType
import re

REGISTRY_VERSION = "MSC-INGEST-ROUTE-CONTRACT-1.1"

_DESTINATIONS = {
    "knowledge": {"label": "Knowledge", "person_scoped": True},
    "timeline": {"label": "Timeline / events", "person_scoped": True},
    "person": {"label": "People / identity", "person_scoped": True},
    "financial": {"label": "Financial review", "person_scoped": True, "candidate": True},
    "medical": {"label": "Medical review", "person_scoped": True, "candidate": True},
    "calendar": {"label": "Calendar review", "person_scoped": True, "candidate": True},
    "relational": {"label": "Relational review", "person_scoped": True, "candidate": True},
    "calibration": {"label": "Calibration review", "person_scoped": False, "candidate": True},
    "growth": {"label": "Growth / learning", "person_scoped": True},
    "multimodal": {"label": "Media analysis", "person_scoped": True},
    "archive": {"label": "Project archive", "person_scoped": False},
    "unclassified": {"label": "Needs classification", "person_scoped": False},
}

_ADAPTER_IDS = {
    "knowledge": "knowledge-fabric", "timeline": "knowledge-fabric",
    "person": "person-store", "growth": "growth-engine",
    "financial": "financial-candidate-registry", "medical": "medical-candidate-registry",
    "calendar": "calendar-candidate-registry", "relational": "relational-candidate-registry",
    "calibration": "calibration-candidate-registry", "archive": "project-artifact-archive",
    "multimodal": None, "unclassified": None,
}
ROUTING_DESTINATIONS = MappingProxyType({
    key: MappingProxyType({**value, "contract_version": REGISTRY_VERSION,
        "owner_decision_required_for_reroute": True,
        "builtin_adapter_id": _ADAPTER_IDS[key],
        "candidate_only": bool(value.get("candidate")),
        "staging_only": _ADAPTER_IDS[key] is None,
        "authoritative_write_permitted": False})
    for key, value in _DESTINATIONS.items()
})

_REVIEW_LANES = frozenset({"unclassified", "format", "routing-conflict", "unsupported-destination", "neutral"})


def route_parts(route):
    if not isinstance(route, str) or len(route) > 1000:
        return ()
    raw = route.strip().replace("\\", "/")
    if not raw or raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        return ()
    parts = raw.split("/")
    if any(not part or part in {".", ".."} or any(ord(ch) < 32 or ord(ch) == 127 for ch in part) for part in parts):
        return ()
    return tuple(part.lower() for part in parts)


def builtin_destination(route):
    parts = route_parts(route)
    if not parts:
        return None
    first = parts[0]
    if first == "review":
        return "unclassified" if len(parts) == 2 and parts[1] in _REVIEW_LANES else None
    if first == "project":
        return "archive" if len(parts) >= 2 else None
    if first == "people":
        # Historical person-scoped paths remain readable and explicitly supported.
        if len(parts) == 2:
            return "person"
        nested = parts[2]
        if nested in ROUTING_DESTINATIONS and nested != "unclassified":
            return nested
        return None
    if first not in ROUTING_DESTINATIONS or first == "unclassified" or len(parts) < 2:
        return None
    if ROUTING_DESTINATIONS[first].get("candidate"):
        if parts[1] != "candidates":
            return None
        if first != "calibration" and len(parts) < 3:
            return None
    return first


def registered_prefix_matches(route, prefix):
    parts, prefix_parts = route_parts(route), route_parts(prefix.rstrip("/") if isinstance(prefix, str) else prefix)
    return bool(parts and prefix_parts and parts[:len(prefix_parts)] == prefix_parts)


def validate_owner_route(route, active_prefixes=()):
    if builtin_destination(route) is not None:
        return
    if any(registered_prefix_matches(route, prefix) for prefix in active_prefixes):
        return
    raise ValueError("unsupported ingest destination")


def route_trace(classification, *, observed=(), explicit_hint=False, format_condition=None):
    """Bounded diagnostic codes only; no path, text, identity or route hint copied."""
    return {
        "schema": "MSC-INGEST-ROUTE-TRACE-1.0",
        "registry_version": REGISTRY_VERSION,
        "classification_version": classification.schema,
        "threshold_policy_version": classification.threshold_policy_version,
        "observed_domain_codes": list(observed),
        "explicit_route_hint_present": bool(explicit_hint),
        "routing_status": classification.routing_status,
        "destination_code": builtin_destination(classification.proposed_route),
        "reason_code": classification.receipt()["reason_code"],
        "disposition": classification.disposition,
        "format_condition": format_condition,
        "authorization_granted": False,
    }
