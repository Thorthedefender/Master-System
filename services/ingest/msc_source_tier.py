"""Evidence Engine source-tier authority.

The normalized tier is an evidentiary property, not a presentation hint:
Tier 1 = direct logs/screenshots/exact timestamps/UI telemetry.
Tier 2 = direct user report/recollection/context/longitudinal priors.
Tier 3 = derived inference/model/simulator/runtime output.

Callers must preserve the declared source label separately and consume only the
normalized decision. Unknown provenance remains unresolved rather than being
silently upgraded.
"""
from __future__ import annotations

import re
from typing import Any


SCHEMA = "MSC-EVIDENCE-SOURCE-TIER-1.0"
NORMALIZED_TIERS = {"tier1", "tier2", "tier3"}

_DIRECT_ARTIFACT_CLASSES = {
    "RAW_SCREENSHOT",
    "RAW_SCREENSHOT_CURRENT_RECOVERED",
    "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
    "RAW_LOG",
    "DIRECT_LOG",
    "UI_TELEMETRY",
}
_TIER1_LABELS = {
    "RAW_SOURCE",
    "DIRECT_LOG",
    "DIRECT_SCREENSHOT",
    "EXACT_TIMESTAMP",
    "UI_TELEMETRY",
    "TIER1",
    "TIER_1",
    "TIER-1",
}
_TIER2_HINTS = {
    "USER_REPORT",
    "DIRECT_REPORT",
    "SELF_REPORT",
    "RECOLLECTION",
    "CONTEXT",
    "CONTEXTUAL_REPORT",
    "LONGITUDINAL_PRIOR",
    "LONGITUDINAL_REPORT",
    "MANUAL_EVIDENCE",
    "MANUAL_PRIOR",
}
_TIER3_HINTS = {
    "DERIVED",
    "MODEL",
    "SIMULATOR",
    "SIMULATION",
    "CALIBRATION",
    "FORECAST",
    "PREDICTION",
    "PROTOCOL",
    "RUNTIME",
    "PROJECT_ARTIFACT",
    "CONTROL_ARTIFACT",
    "DASHBOARD",
}


def _tokens(value: Any) -> set[str]:
    text = str(value or "").strip().upper()
    if not text:
        return set()
    normalized = re.sub(r"[^A-Z0-9]+", "_", text).strip("_")
    parts = {part for part in normalized.split("_") if part}
    return {text, normalized, *parts}


def _contains_hint(tokens: set[str], hints: set[str]) -> bool:
    haystack = "_".join(sorted(tokens))
    return any(
        hint in tokens
        or hint in haystack
        for hint in hints
    )


def assign_source_tier(
    *,
    declared_source_tier: Any = None,
    artifact_class: Any = None,
    raw_source: bool = False,
    trusted_manifest: bool = False,
    source_kind: Any = None,
    content_origin: Any = None,
) -> dict[str, Any]:
    declared = str(declared_source_tier or "").strip()
    artifact = str(artifact_class or "").strip().upper()
    source = str(source_kind or "").strip()
    origin = str(content_origin or "").strip()

    signals = (
        _tokens(declared)
        | _tokens(artifact)
        | _tokens(source)
        | _tokens(origin)
    )
    explicit_tier = None
    normalized_declared = re.sub(
        r"[^a-z0-9]+",
        "",
        declared.lower(),
    )
    if normalized_declared == "tier1":
        explicit_tier = "tier1"
    elif normalized_declared == "tier2":
        explicit_tier = "tier2"
    elif normalized_declared == "tier3":
        explicit_tier = "tier3"

    direct_artifact = artifact in _DIRECT_ARTIFACT_CLASSES
    direct_label = bool(
        _TIER1_LABELS & signals
        or _contains_hint(signals, {"RAW_SOURCE", "UI_TELEMETRY"})
    )
    direct_provenance = bool(
        raw_source
        and (
            direct_artifact
            or direct_label
            or explicit_tier == "tier1"
        )
    )

    tier2_semantics = _contains_hint(signals, _TIER2_HINTS)
    tier3_semantics = _contains_hint(signals, _TIER3_HINTS)

    if direct_provenance:
        normalized = "tier1"
        status = "assigned"
        basis = "direct_observable_source"
    elif tier3_semantics:
        normalized = "tier3"
        status = (
            "capped"
            if explicit_tier in {"tier1", "tier2"}
            else "assigned"
        )
        basis = "derived_or_model_source"
    elif explicit_tier == "tier3":
        normalized = "tier3"
        status = "assigned"
        basis = "explicit_tier3"
    elif tier2_semantics or explicit_tier == "tier2":
        normalized = "tier2"
        status = "assigned"
        basis = "direct_report_or_context"
    elif explicit_tier == "tier1":
        # Tier 1 needs direct-source corroboration. A bare label is insufficient.
        normalized = None
        status = "unresolved"
        basis = "tier1_claim_lacks_direct_source_provenance"
    else:
        normalized = None
        status = "unresolved"
        basis = "insufficient_source_tier_provenance"

    strongest_supported = normalized
    return {
        "schema": SCHEMA,
        "authority": "evidence_engine",
        "status": status,
        "normalized_tier": normalized,
        "strongest_supported_tier": strongest_supported,
        "declared_source_tier": declared or None,
        "artifact_class": artifact or None,
        "raw_source": bool(raw_source),
        "trusted_manifest": bool(trusted_manifest),
        "source_kind": source or None,
        "content_origin": origin or None,
        "assignment_basis": basis,
        "tier1_direct_provenance_required": True,
        "lower_tier_may_self_promote": False,
        "derived_engines_may_override": False,
        "presentation_may_redefine": False,
    }


def authoritative_source_tier(
    assignment: Any,
    *,
    required: bool = False,
) -> str | None:
    if not isinstance(assignment, dict):
        if required:
            raise ValueError("authoritative source-tier assignment is required")
        return None
    if assignment.get("schema") != SCHEMA:
        if required:
            raise ValueError("unsupported source-tier assignment schema")
        return None
    tier = str(assignment.get("normalized_tier") or "").strip().lower()
    if tier not in NORMALIZED_TIERS:
        if required:
            raise ValueError("source tier is unresolved")
        return None
    return tier
