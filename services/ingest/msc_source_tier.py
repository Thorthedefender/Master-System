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

from services.ingest.msc_dashboard_evidence_guard import dashboard_provenance


SCHEMA = "MSC-EVIDENCE-SOURCE-TIER-1.0"
CONTEXTUAL_TELEMETRY_SCHEMA = "MSC-EVIDENCE-CONTEXTUAL-TELEMETRY-1.0"
NORMALIZED_TIERS = {"tier1", "tier2", "tier3"}
_CONTEXTUAL_TELEMETRY_ALIASES = {
    "music": "music",
    "spotify": "music",
    "playlist": "music",
    "music_theme": "music",
    "music_save": "music",
    "presence": "presence",
    "presence_only": "presence",
    "online": "presence",
    "online_status": "presence",
    "last_seen": "presence",
    "profile_status": "presence",
    "social_hint": "social_hint",
    "social_activity": "social_hint",
    "group_activity": "social_hint",
    "social_context": "social_hint",
}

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

    dashboard_output = dashboard_provenance(
        declared_source_tier=declared, artifact_class=artifact,
        source_kind=source, content_origin=origin,
    )
    if dashboard_output:
        normalized = "tier3"
        status = "capped" if explicit_tier in {"tier1", "tier2"} or raw_source else "assigned"
        basis = "dashboard_presentation_only"
    elif signals & {
        "CONVERSATION_DERIVED_SUPPLEMENT",
        "CONVERSATION_RECOVERY_SUPPLEMENT",
        "CONVERSATION_DERIVED_RECOVERY",
    }:
        # A contradictory raw flag or direct-tier claim cannot promote recovery.
        normalized = "tier3"
        status = "capped" if explicit_tier in {"tier1", "tier2"} or direct_provenance or raw_source else "assigned"
        basis = "derived_or_model_source"
    elif direct_provenance:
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
        "basis": basis,
        "tier1_direct_provenance_required": True,
        "lower_tier_may_self_promote": False,
        "derived_engines_may_override": False,
        "presentation_may_redefine": False,
        "dashboard_evidence_prohibited": dashboard_output,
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
    if dashboard_provenance(provenance=assignment):
        return "tier3"
    tier = str(assignment.get("normalized_tier") or "").strip().lower()
    if tier not in NORMALIZED_TIERS:
        if required:
            raise ValueError("source tier is unresolved")
        return None
    return tier


STORY_VIEWER_ERROR = "MSC-STORY-VIEWER-OFFLINE-264"


def story_viewer_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit CAP-264 metadata; do not scan free text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in {"story_viewer_telemetry", "telegram_story_viewer",
                    "telegram_story_viewer_telemetry", "story_viewer"})
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-TELEGRAM-STORY-VIEWER-1.0" or any(
                item.get(k) is not None for k in ("story_viewer_telemetry",
                    "telegram_story_viewer", "telegram_story_viewer_telemetry", "story_viewer")):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor", "decoder"))
    return False


def require_offline_story_viewer(*labels: Any, provenance: Any = None) -> None:
    if story_viewer_provenance(*labels, provenance=provenance):
        raise ValueError(STORY_VIEWER_ERROR + ": use isolated source decoder; native routing pending")



STORY_REACTION_ERROR = "MSC-STORY-REACTION-OFFLINE-265"


def story_reaction_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared Story reaction telemetry, never free text."""
    keys = {"story_reaction", "telegram_story_reaction", "story_reaction_telemetry",
            "telegram_story_reaction_telemetry", "story_reaction_receipt",
            "telegram_story_reaction_receipt"}

    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_") in keys)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-TELEGRAM-STORY-REACTION-1.0"
                or any(item.get(k) is not None for k in keys)
                or item.get("story_reacted") is not None):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor", "decoder"))
    return False


def require_offline_story_telemetry(*labels: Any, provenance: Any = None) -> None:
    """Keep both isolated Story decoders out of generic native write paths."""
    require_offline_story_viewer(*labels, provenance=provenance)
    if story_reaction_provenance(*labels, provenance=provenance):
        raise ValueError(STORY_REACTION_ERROR + ": use isolated source decoder; native routing pending")



CHAT_FOLDER_ERROR = "MSC-CHAT-FOLDER-OFFLINE-267"
CHAT_FOLDER_LABELS = frozenset({"chat_folder_membership", "telegram_chat_folder_membership"})


def chat_folder_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit folder metadata, not natural-language chat text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in CHAT_FOLDER_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-TELEGRAM-CHAT-FOLDER-MEMBERSHIP-1.0"
                or any(item.get(k) is not None for k in CHAT_FOLDER_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance", "source_policy"))
    return False



CHAT_PIN_ERROR = "MSC-CHAT-PIN-OFFLINE-268"
CHAT_PIN_LABELS = frozenset({"pinned_chat", "telegram_pinned_chat", "chat_pin", "telegram_chat_pin"})


def chat_pin_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit chat pin provenance, never free-text chat content."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in CHAT_PIN_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-TELEGRAM-PINNED-CHAT-1.0"
                or any(item.get(k) is not None for k in CHAT_PIN_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance", "source_policy"))
    return False



UNREAD_COUNTER_ERROR = "MSC-UNREAD-COUNTER-OFFLINE-269"
UNREAD_COUNTER_LABELS = frozenset({"unread_counter", "telegram_unread_counter",
                                   "chat_unread_counter", "telegram_chat_unread_counter"})


def unread_counter_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit unread UI metadata, not ordinary message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in UNREAD_COUNTER_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-TELEGRAM-UNREAD-COUNTER-1.0"
                or any(item.get(k) is not None for k in UNREAD_COUNTER_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance", "source_policy"))
    return False


CHAT_UI_NONRELATIONAL_ERROR = "MSC-CHAT-UI-NONRELATIONAL-270"


def chat_ui_organizational_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Folder, pin and unread metadata are not relational evidence."""
    return any(check(*labels, provenance=provenance) for check in (
        chat_folder_provenance, chat_pin_provenance, unread_counter_provenance))


def require_nonrelational_chat_ui(*labels: Any, provenance: Any = None) -> None:
    if chat_ui_organizational_provenance(*labels, provenance=provenance):
        raise ValueError(CHAT_UI_NONRELATIONAL_ERROR +
                         ": organizational/account UI metadata cannot create relational evidence")



ONLINE_SNAPSHOT_ERROR = "MSC-ONLINE-SNAPSHOT-OFFLINE-271"
ONLINE_SNAPSHOT_LABELS = frozenset({"telegram_online_snapshot", "presence_online_now",
                                   "telegram_presence_online_now"})


def online_snapshot_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared anonymous snapshot records, not message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in ONLINE_SNAPSHOT_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-TELEGRAM-ONLINE-SNAPSHOT-1.0"
                or any(item.get(k) is not None for k in ONLINE_SNAPSHOT_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance",
                                          "source_policy"))
    return False


EXACT_STATUS_CATEGORY_ERROR = "MSC-EXACT-STATUS-CATEGORY-OFFLINE-272"
EXACT_STATUS_CATEGORY_LABELS = frozenset({"telegram_exact_status_category", "presence_exact_status_category"})


def exact_status_category_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared anonymous exact status category records, not message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in EXACT_STATUS_CATEGORY_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-TELEGRAM-EXACT-STATUS-CATEGORY-1.0"
                or any(item.get(k) is not None for k in EXACT_STATUS_CATEGORY_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance",
                                          "source_policy"))
    return False


PRESENCE_PRECISION_ERROR = "MSC-PRESENCE-PRECISION-OFFLINE-273"
PRESENCE_PRECISION_LABELS = frozenset({"telegram_presence_precision", "presence_precision_category"})


def presence_precision_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared anonymous precision category records, not message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PRESENCE_PRECISION_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-TELEGRAM-PRESENCE-PRECISION-1.0"
                or any(item.get(k) is not None for k in PRESENCE_PRECISION_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance",
                                          "source_policy"))
    return False


STATUS_LOCALIZATION_FIXTURE_ERROR = "MSC-STATUS-LOCALIZATION-FIXTURE-OFFLINE-274"
STATUS_LOCALIZATION_FIXTURE_LABELS = frozenset({"telegram_status_localization_fixture", "status_localization_fixture"})


def status_localization_fixture_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared synthetic localization fixture records, not message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in STATUS_LOCALIZATION_FIXTURE_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-TELEGRAM-STATUS-LOCALIZATION-FIXTURE-1.0"
                or any(item.get(k) is not None for k in STATUS_LOCALIZATION_FIXTURE_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance",
                                          "source_policy"))
    return False


EXPLICIT_DECLARATIONS_ERROR = "MSC-EXPLICIT-DECLARATIONS-OFFLINE-275"
EXPLICIT_DECLARATIONS_LABELS = frozenset({"explicit_availability_declarations", "availability_willingness_declarations"})


def explicit_declarations_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared anonymous declaration category records, not message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in EXPLICIT_DECLARATIONS_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-EXPLICIT-AVAILABILITY-DECLARATIONS-1.0"
                or any(item.get(k) is not None for k in EXPLICIT_DECLARATIONS_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance",
                                          "source_policy"))
    return False


EXPLICIT_DEFERMENT_ERROR = "MSC-EXPLICIT-DEFERMENT-OFFLINE-276"
EXPLICIT_DEFERMENT_LABELS = frozenset({"explicit_deferment", "explicit_deferment_declaration"})


def explicit_deferment_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared anonymous deferment category records, not message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in EXPLICIT_DEFERMENT_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-EXPLICIT-DEFERMENT-1.0"
                or any(item.get(k) is not None for k in EXPLICIT_DEFERMENT_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance",
                                          "source_policy"))
    return False


EXPLICIT_REFUSAL_ERROR = "MSC-EXPLICIT-REFUSAL-OFFLINE-277"
EXPLICIT_REFUSAL_LABELS = frozenset({"explicit_refusal", "explicit_refusal_declaration"})


def explicit_refusal_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared anonymous refusal category records, not message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in EXPLICIT_REFUSAL_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-EXPLICIT-REFUSAL-1.0"
                or any(item.get(k) is not None for k in EXPLICIT_REFUSAL_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance",
                                          "source_policy"))
    return False


DECLARATION_REVISION_FIXTURE_ERROR = "MSC-DECLARATION-REVISION-FIXTURE-OFFLINE-278"
DECLARATION_REVISION_FIXTURE_LABELS = frozenset({"declaration_revision_fixture", "temporal_declaration_fixture"})


def declaration_revision_fixture_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared synthetic temporal declaration fixture records, not message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in DECLARATION_REVISION_FIXTURE_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-DECLARATION-REVISION-FIXTURE-1.0"
                or any(item.get(k) is not None for k in DECLARATION_REVISION_FIXTURE_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance",
                                          "source_policy"))
    return False


CONSTRAINT_ATTRIBUTION_ERROR = "MSC-CONSTRAINT-ATTRIBUTION-OFFLINE-279"
CONSTRAINT_ATTRIBUTION_LABELS = frozenset({"constraint_attribution", "external_constraint_attribution"})


def constraint_attribution_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared anonymous constraint attribution category records, not message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in CONSTRAINT_ATTRIBUTION_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-CONSTRAINT-ATTRIBUTION-1.0"
                or any(item.get(k) is not None for k in CONSTRAINT_ATTRIBUTION_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance",
                                          "source_policy"))
    return False


PERSONAL_MORPHOLOGY_PRIOR_ERROR = "MSC-PERSONAL-MORPHOLOGY-PRIOR-EXCLUDED-280"
PERSONAL_MORPHOLOGY_PRIOR_LABELS = frozenset({"personal_message_morphology_prior", "message_morphology_intensity_prior"})


def personal_morphology_prior_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared explicitly declared personal morphology prior records, not message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_MORPHOLOGY_PRIOR_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-PERSONAL-MORPHOLOGY-PRIOR-1.0"
                or any(item.get(k) is not None for k in PERSONAL_MORPHOLOGY_PRIOR_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance",
                                          "source_policy"))
    return False


MORPHOLOGY_STATE_ERROR = "MSC-MORPHOLOGY-STATE-EXCLUDED-282"
MORPHOLOGY_ONLY_LABELS = frozenset({"message_morphology_only", "morphology_only", "message_shape_only"})


def morphology_only_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit morphology-only provenance, not message text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in MORPHOLOGY_ONLY_LABELS)
    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-MESSAGE-MORPHOLOGY-ONLY-1.0"
                or any(item.get(k) is not None for k in MORPHOLOGY_ONLY_LABELS)):
            return True
        if any(matches(item.get(k)) for k in ("telemetry_kind", "modality",
                "source_kind", "content_origin", "contextual_telemetry_kind",
                "context_key", "metric_key")):
            return True
        stack.extend(item.get(k) for k in ("metadata", "coverage", "source_cursor",
                                          "decoder", "contextual_telemetry_governance",
                                          "source_policy"))
    return False



def require_nonrelational_morphology(*labels: Any, provenance: Any = None) -> None:
    """Reject declared morphology-only or personal-prior input at evidence/state boundaries."""
    if personal_morphology_prior_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_MORPHOLOGY_PRIOR_ERROR + ": person-specific intensity prior excluded")
    if morphology_only_provenance(*labels, provenance=provenance):
        raise ValueError(MORPHOLOGY_STATE_ERROR + ": morphology alone cannot authorize state changes")

ATTENTION_SWITCH_CANDIDATE_ERROR = "MSC-ATTENTION-SWITCH-CANDIDATE-EXCLUDED-290"
ATTENTION_SWITCH_CANDIDATE_LABELS = frozenset({
    "chat_switch_candidate", "attention_switch_candidate",
    "chat_switch_attention_switch_candidate",
})


def attention_switch_candidate_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared candidate provenance, never infer attention from text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in ATTENTION_SWITCH_CANDIDATE_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-ATTENTION-SWITCH-CANDIDATE-1.0"
                or any(item.get(key) is not None
                       for key in ATTENTION_SWITCH_CANDIDATE_LABELS)):
            return True
        if any(matches(item.get(key)) for key in (
                "telemetry_kind", "modality", "source_kind", "content_origin",
                "contextual_telemetry_kind", "context_key", "metric_key",
                "classification", "candidate_kind")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder",
            "contextual_telemetry_governance", "source_policy"))
    return False


def require_no_attention_switch_candidate(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared hidden-attention hypotheses from native evidence paths."""
    if attention_switch_candidate_provenance(*labels, provenance=provenance):
        raise ValueError(ATTENTION_SWITCH_CANDIDATE_ERROR +
                         ": candidate is not observed evidence or state authority")


MULTICHAT_SUSTAIN_WEIGHTING_ERROR = "MSC-MULTICHAT-SUSTAIN-WEIGHTING-EXCLUDED-293"
MULTICHAT_SUSTAIN_WEIGHTING_LABELS = frozenset({
    "multi_chat_sustain_weighting", "multichat_sustain_weighting",
    "concurrent_chat_sustain_weighting", "multi_chat_sustain_confidence_boost",
})


def multichat_sustain_weighting_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared weighting records, never infer behavior from activity."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in MULTICHAT_SUSTAIN_WEIGHTING_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == "MSC-MULTICHAT-SUSTAIN-WEIGHTING-1.0"
                or any(item.get(key) is not None
                       for key in MULTICHAT_SUSTAIN_WEIGHTING_LABELS)):
            return True
        if any(matches(item.get(key)) for key in (
                "telemetry_kind", "modality", "source_kind", "content_origin",
                "contextual_telemetry_kind", "context_key", "metric_key",
                "classification", "sustain_basis", "confidence_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder",
            "contextual_telemetry_governance", "source_policy"))
    return False


def require_no_multichat_sustain_weighting(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared concurrency-derived relationship weighting."""
    if multichat_sustain_weighting_provenance(*labels, provenance=provenance):
        raise ValueError(MULTICHAT_SUSTAIN_WEIGHTING_ERROR +
                         ": concurrent channel activity cannot authorize personal weighting")


HALO_ICON_ONLY_ERROR = "MSC-HALO-ICON-ONLY-EXCLUDED-294"
HALO_ICON_ONLY_LABELS = frozenset({
    "halo_icon_only", "halo_only_reciprocity", "halo_sticker_specificity",
    "standalone_halo_specificity", "halo_icon_only_calibration",
})


def halo_icon_only_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared icon-only authority, not sticker content or behavior."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in HALO_ICON_ONLY_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-HALO-ICON-ONLY-1.0":
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "content_origin", "classification", "metric_key",
                "context_key", "source_basis", "confidence_basis",
                "calibration_basis", "reciprocity_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy"))
    return False


def require_no_halo_icon_only_authority(*labels: Any, provenance: Any = None) -> None:
    """An icon alone cannot authorize personal or calibration conclusions."""
    if halo_icon_only_provenance(*labels, provenance=provenance):
        raise ValueError(HALO_ICON_ONLY_ERROR + ": icon-only authority is excluded")


ATTENTION_ALLOCATION_PRIOR_ERROR = "MSC-ATTENTION-ALLOCATION-PRIOR-EXCLUDED-295"
ATTENTION_ALLOCATION_PRIOR_LABELS = frozenset({
    "interaction_priority_prior", "attention_allocation_prior",
    "interaction_priority_candidate_prior", "attention_allocation_candidate_prior",
    "interaction_priority_attention_allocation_candidate_prior",
    "interaction_priority_attention_allocation_prior",
    "personal_attention_rank_prior",
})


def attention_allocation_prior_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Identify declared prior provenance, without reading personal activity."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold()
        if value.startswith("dyadic_attention_priority."):
            value = value.split(".", 1)[1]
        return (re.sub(r"[^a-z0-9]+", "_", value).strip("_")
                in ATTENTION_ALLOCATION_PRIOR_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-ATTENTION-ALLOCATION-PRIOR-1.0":
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "content_origin", "classification", "context_key",
                "candidate_key", "metric_key", "prior_kind", "prior_basis",
                "confidence_basis", "calibration_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_attention_allocation_prior(*labels: Any, provenance: Any = None) -> None:
    """Declared personal attention-allocation priors cannot supply authority."""
    if attention_allocation_prior_provenance(*labels, provenance=provenance):
        raise ValueError(ATTENTION_ALLOCATION_PRIOR_ERROR +
                         ": declared personal attention prior is excluded")


OBSERVABLE_DEPTH_FRONTIER_ERROR = "MSC-PERSONAL-OBSERVABLE-DEPTH-EXCLUDED-297"
OBSERVABLE_DEPTH_FRONTIER_LABELS = frozenset({
    "d_observable", "d_inspection", "d_observable_depth_frontier",
    "d_inspection_depth_frontier", "personal_observable_depth_frontier",
})


def observable_depth_frontier_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit personal frontier declarations, not generic telemetry."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in OBSERVABLE_DEPTH_FRONTIER_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-OBSERVABLE-DEPTH-FRONTIER-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "content_origin", "classification", "metric_key",
                "context_key", "frontier_kind", "depth_kind", "depth_basis",
                "domain_key", "source_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_observable_depth_frontier(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared personal observable-depth frontier authority."""
    if observable_depth_frontier_provenance(*labels, provenance=provenance):
        raise ValueError(OBSERVABLE_DEPTH_FRONTIER_ERROR +
                         ": declared personal depth frontier is excluded")


FLOW_DEPTH_FRONTIER_ERROR = "MSC-PERSONAL-FLOW-DEPTH-EXCLUDED-298"
FLOW_DEPTH_FRONTIER_LABELS = frozenset({
    "d_flow", "d_flow_depth_frontier", "personal_flow_depth_frontier",
})


def flow_depth_frontier_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit personal flow frontier declarations, not generic live flow."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in FLOW_DEPTH_FRONTIER_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-FLOW-DEPTH-FRONTIER-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "content_origin", "classification", "metric_key",
                "context_key", "frontier_kind", "depth_kind", "depth_basis",
                "domain_key", "source_basis", "frontier_lane")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_flow_depth_frontier(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared personal flow-depth frontier authority."""
    if flow_depth_frontier_provenance(*labels, provenance=provenance):
        raise ValueError(FLOW_DEPTH_FRONTIER_ERROR +
                         ": declared personal flow-depth frontier is excluded")


SELECTABLE_DEPTH_FRONTIER_ERROR = "MSC-PERSONAL-SELECTABLE-DEPTH-EXCLUDED-299"
SELECTABLE_DEPTH_FRONTIER_LABELS = frozenset({
    "d_selectable", "d_selectable_depth_frontier", "personal_selectable_depth_frontier",
})


def selectable_depth_frontier_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit personal selectable frontier declarations."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in SELECTABLE_DEPTH_FRONTIER_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-SELECTABLE-DEPTH-FRONTIER-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "content_origin", "classification", "metric_key",
                "context_key", "frontier_kind", "depth_kind", "depth_basis",
                "domain_key", "source_basis", "frontier_lane")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_selectable_depth_frontier(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared personal selectable-depth frontier authority."""
    if selectable_depth_frontier_provenance(*labels, provenance=provenance):
        raise ValueError(SELECTABLE_DEPTH_FRONTIER_ERROR +
                         ": declared personal selectable-depth frontier is excluded")


SELECTED_DEPTH_FRONTIER_ERROR = "MSC-PERSONAL-SELECTED-DEPTH-EXCLUDED-300"
SELECTED_DEPTH_FRONTIER_LABELS = frozenset({
    "d_selected", "d_selected_depth_frontier", "personal_selected_depth_frontier",
})


def selected_depth_frontier_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit personal selected frontier declarations."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in SELECTED_DEPTH_FRONTIER_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-SELECTED-DEPTH-FRONTIER-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "content_origin", "classification", "metric_key",
                "context_key", "frontier_kind", "depth_kind", "depth_basis",
                "domain_key", "source_basis", "frontier_lane")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_selected_depth_frontier(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared personal selected-depth frontier authority."""
    if selected_depth_frontier_provenance(*labels, provenance=provenance):
        raise ValueError(SELECTED_DEPTH_FRONTIER_ERROR +
                         ": declared personal selected-depth frontier is excluded")


ENACTED_DEPTH_FRONTIER_ERROR = "MSC-PERSONAL-ENACTED-DEPTH-EXCLUDED-301"
ENACTED_DEPTH_FRONTIER_LABELS = frozenset({
    "d_enacted", "d_enacted_depth_frontier", "personal_enacted_depth_frontier",
})


def enacted_depth_frontier_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit personal enacted frontier declarations."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in ENACTED_DEPTH_FRONTIER_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-ENACTED-DEPTH-FRONTIER-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "content_origin", "classification", "metric_key",
                "context_key", "frontier_kind", "depth_kind", "depth_basis",
                "domain_key", "source_basis", "frontier_lane")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_enacted_depth_frontier(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared personal enacted-depth frontier authority."""
    if enacted_depth_frontier_provenance(*labels, provenance=provenance):
        raise ValueError(ENACTED_DEPTH_FRONTIER_ERROR +
                         ": declared personal enacted-depth frontier is excluded")


FLOOR_DEPTH_FRONTIER_ERROR = "MSC-PERSONAL-FLOOR-DEPTH-EXCLUDED-302"
FLOOR_DEPTH_FRONTIER_LABELS = frozenset({
    "d_floor", "d_floor_depth_frontier", "personal_floor_depth_frontier",
})


def floor_depth_frontier_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit personal floor frontier declarations."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in FLOOR_DEPTH_FRONTIER_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-FLOOR-DEPTH-FRONTIER-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "content_origin", "classification", "metric_key",
                "context_key", "frontier_kind", "depth_kind", "depth_basis",
                "domain_key", "source_basis", "frontier_lane", "node_key", "coordinate_key")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_floor_depth_frontier(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared personal floor-depth frontier authority."""
    if floor_depth_frontier_provenance(*labels, provenance=provenance):
        raise ValueError(FLOOR_DEPTH_FRONTIER_ERROR +
                         ": declared personal floor-depth frontier is excluded")


CONSTRUCTION_DEPTH_FRONTIER_ERROR = "MSC-PERSONAL-CONSTRUCTION-DEPTH-EXCLUDED-303"
CONSTRUCTION_DEPTH_FRONTIER_LABELS = frozenset({
    "d_construction", "d_construction_depth_frontier", "personal_construction_depth_frontier",
})


def construction_depth_frontier_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit personal construction frontier declarations."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in CONSTRUCTION_DEPTH_FRONTIER_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-CONSTRUCTION-DEPTH-FRONTIER-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "content_origin", "classification", "metric_key",
                "context_key", "frontier_kind", "depth_kind", "depth_basis",
                "domain_key", "source_basis", "frontier_lane", "node_key", "coordinate_key")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_construction_depth_frontier(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared personal construction-depth frontier authority."""
    if construction_depth_frontier_provenance(*labels, provenance=provenance):
        raise ValueError(CONSTRUCTION_DEPTH_FRONTIER_ERROR +
                         ": declared personal construction-depth frontier is excluded")


STATE_RETURN_ERROR = "MSC-PERSONAL-STATE-RETURN-EXCLUDED-304"
STATE_RETURN_LABELS = frozenset({
    "statereturn", "state_return", "state_return_classification", "statereturn_classification",
    "personal_state_return",
})


def state_return_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared state-return authority, never interpret personal text."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in STATE_RETURN_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-STATE-RETURN-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "content_origin", "classification", "metric_key",
                "context_key", "return_kind", "return_class", "return_type",
                "return_basis", "state_basis", "source_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_state_return_authority(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared personal state-return authority."""
    if state_return_provenance(*labels, provenance=provenance):
        raise ValueError(STATE_RETURN_ERROR + ": declared personal state-return authority is excluded")


CONSTRAINT_RETURN_ERROR = "MSC-PERSONAL-CONSTRAINT-RETURN-EXCLUDED-305"
CONSTRAINT_RETURN_LABELS = frozenset({
    "constraintreturn", "constraint_return", "constraint_return_classification",
    "constraintreturn_classification", "personal_constraint_return",
})


def constraint_return_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared constraint-return authority, not ordinary boundaries."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in CONSTRAINT_RETURN_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-CONSTRAINT-RETURN-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "content_origin", "classification", "metric_key",
                "context_key", "return_kind", "return_class", "return_type",
                "return_basis", "constraint_basis", "source_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_constraint_return_authority(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared personal constraint-return authority."""
    if constraint_return_provenance(*labels, provenance=provenance):
        raise ValueError(CONSTRAINT_RETURN_ERROR + ": declared personal constraint-return authority is excluded")


PERSONAL_RECALIBRATION_ERROR = "MSC-PERSONAL-RECALIBRATION-EXCLUDED-306"
PERSONAL_RECALIBRATION_LABELS = frozenset({
    "sept_29_high_receive_agency_recalibration",
    "sept29_high_receive_agency_recalibration",
    "lt_muac_0_3_r6_sept29_high_receive_recalibration",
    "ge_official_live_calibration_2026_09_29",
    "personal_high_receive_agency_recalibration",
})


def personal_recalibration_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared source-specific personal calibration authority."""
    def matches(value):
        if not isinstance(value, str):
            return False
        normalized = re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
        return normalized.removesuffix("_md") in PERSONAL_RECALIBRATION_LABELS

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-RECALIBRATION-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "calibration_basis", "measurement_architecture",
                "source_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_recalibration(*labels: Any, provenance: Any = None) -> None:
    if personal_recalibration_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_RECALIBRATION_ERROR + ": declared personal recalibration authority is excluded")


PERSONAL_RECEIVE_FRONTIER_ERROR = "MSC-PERSONAL-RECEIVE-FRONTIER-EXCLUDED-307"
PERSONAL_RECEIVE_FRONTIER_LABELS = frozenset({
    "r_receivefrontier_els", "r_receive_frontier_els",
    "r_receivefrontier_els_r7_confirmed",
    "r_receive_frontier_els_r7_confirmed",
    "personal_receive_frontier", "personal_receive_frontier_authority",
})


def personal_receive_frontier_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit person-specific frontier authority, not generic receive data."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_RECEIVE_FRONTIER_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-RECEIVE-FRONTIER-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_receive_frontier(*labels: Any, provenance: Any = None) -> None:
    if personal_receive_frontier_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_RECEIVE_FRONTIER_ERROR + ": declared personal receive-frontier authority is excluded")


PERSONAL_R8_ADJACENCY_ERROR = "MSC-PERSONAL-R8-ADJACENCY-EXCLUDED-308"
PERSONAL_R8_ADJACENCY_LABELS = frozenset({
    "r8_receive", "r8_receive_inspectable_adjacent_not_formally_installed",
    "personal_r8_receive_adjacency", "personal_r8_adjacency_authority",
})


def personal_r8_adjacency_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared source-specific adjacency, not generic adjacency metadata."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_R8_ADJACENCY_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-R8-ADJACENCY-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_r8_adjacency(*labels: Any, provenance: Any = None) -> None:
    if personal_r8_adjacency_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_R8_ADJACENCY_ERROR + ": declared personal R8 adjacency authority is excluded")


PERSONAL_R9_CHOICE_TOPIC_ERROR = "MSC-PERSONAL-R9-CHOICE-TOPIC-EXCLUDED-309"
PERSONAL_R9_CHOICE_TOPIC_LABELS = frozenset({
    "r9_dc_choice_topic_receive", "r9_dc_choice_topic_receive_confirmed_open",
    "personal_r9_choice_topic_receive", "personal_r9_choice_topic_authority",
})


def personal_r9_choice_topic_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared source-specific authority, not generic topic metadata."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_R9_CHOICE_TOPIC_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-R9-CHOICE-TOPIC-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_r9_choice_topic(*labels: Any, provenance: Any = None) -> None:
    if personal_r9_choice_topic_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_R9_CHOICE_TOPIC_ERROR + ": declared personal R9 choice-topic authority is excluded")


PERSONAL_RC_INITIATION_ERROR = "MSC-PERSONAL-RC-INITIATION-EXCLUDED-310"
PERSONAL_RC_INITIATION_LABELS = frozenset({
    "rc_initiation_4_installed", "personal_rc_initiation",
    "personal_rc_initiation_calibration", "personal_rc_initiation_authority",
})


def personal_rc_initiation_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared source-specific calibration authority, not generic initiation."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_RC_INITIATION_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-RC-INITIATION-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis", "initiation_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_rc_initiation(*labels: Any, provenance: Any = None) -> None:
    if personal_rc_initiation_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_RC_INITIATION_ERROR + ": declared personal RC initiation authority is excluded")


PERSONAL_RC_ESCALATION_ERROR = "MSC-PERSONAL-RC-ESCALATION-EXCLUDED-311"
PERSONAL_RC_ESCALATION_LABELS = frozenset({
    "rc_escalation_1_installed", "personal_rc_escalation",
    "personal_rc_escalation_calibration", "personal_rc_escalation_authority",
})


def personal_rc_escalation_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared source-specific calibration authority, not generic escalation."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_RC_ESCALATION_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-RC-ESCALATION-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis", "escalation_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_rc_escalation(*labels: Any, provenance: Any = None) -> None:
    if personal_rc_escalation_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_RC_ESCALATION_ERROR + ": declared personal RC escalation authority is excluded")


PERSONAL_HIGH_R_RECIPROCITY_ERROR = "MSC-PERSONAL-HIGH-R-RECIPROCITY-EXCLUDED-312"
PERSONAL_HIGH_R_RECIPROCITY_LABELS = frozenset({
    "els_highr_samecodereciprocity", "els_highr_samecodereciprocity_not_established",
    "els_high_r_same_code_reciprocity", "els_high_r_same_code_reciprocity_not_established",
    "personal_high_r_reciprocity", "personal_high_r_reciprocity_authority",
})


def personal_high_r_reciprocity_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared source-specific personal reciprocity authority."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_HIGH_R_RECIPROCITY_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-HIGH-R-RECIPROCITY-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis", "reciprocity_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_high_r_reciprocity(*labels: Any, provenance: Any = None) -> None:
    if personal_high_r_reciprocity_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_HIGH_R_RECIPROCITY_ERROR + ": declared personal high-R reciprocity authority is excluded")


PERSONAL_EXPRESSIVE_HIGH_R_INITIATION_ERROR = "MSC-PERSONAL-EXPRESSIVE-HIGH-R-INITIATION-EXCLUDED-313"
PERSONAL_EXPRESSIVE_HIGH_R_INITIATION_LABELS = frozenset({
    "els_expressivehighrinitiation", "els_expressivehighrinitiation_not_established",
    "els_expressive_high_r_initiation", "els_expressive_high_r_initiation_not_established",
    "personal_expressive_high_r_initiation", "personal_expressive_high_r_initiation_authority",
})


def personal_expressive_high_r_initiation_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared source-specific personal expressive initiation authority."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_EXPRESSIVE_HIGH_R_INITIATION_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-EXPRESSIVE-HIGH-R-INITIATION-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis", "initiation_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_expressive_high_r_initiation(*labels: Any, provenance: Any = None) -> None:
    if personal_expressive_high_r_initiation_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_EXPRESSIVE_HIGH_R_INITIATION_ERROR + ": declared personal expressive initiation authority is excluded")


PERSONAL_C_TO_D_STAGE_ERROR = "MSC-PERSONAL-C-TO-D-STAGE-EXCLUDED-314"
PERSONAL_C_TO_D_STAGE_LABELS = frozenset({
    "c_d_stage_model", "c_to_d_stage_model",
    "lt_c_to_d_c4_frontier_rerun_2026_09_29",
    "personal_c_to_d_stage", "personal_c_to_d_stage_model", "personal_c_to_d_stage_authority",
})


def personal_c_to_d_stage_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared legacy personal stage authority, not generic workflow stages."""
    def matches(value):
        if not isinstance(value, str):
            return False
        normalized = re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
        return normalized.removesuffix("_md") in PERSONAL_C_TO_D_STAGE_LABELS

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-C-TO-D-STAGE-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis", "stage_model", "stage_basis",
                "selection_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_c_to_d_stage(*labels: Any, provenance: Any = None) -> None:
    if personal_c_to_d_stage_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_C_TO_D_STAGE_ERROR + ": declared personal stage-model authority is excluded")


PERSONAL_C1_PARTNER_VIABILITY_ERROR = "MSC-PERSONAL-C1-PARTNER-VIABILITY-EXCLUDED-315"
PERSONAL_C1_PARTNER_VIABILITY_LABELS = frozenset({
    "c1_active_partner_viability_evaluation", "c1_partner_viability_evaluation",
    "partner_viability_evaluation", "partnerviabilityevaluation",
    "personal_c1_partner_viability", "personal_c1_partner_viability_authority",
})


def personal_c1_partner_viability_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared personal viability authority, not a bare C1 identifier."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_C1_PARTNER_VIABILITY_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-C1-PARTNER-VIABILITY-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis", "stage_model", "stage_basis",
                "selection_basis", "viability_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_c1_partner_viability(*labels: Any, provenance: Any = None) -> None:
    if personal_c1_partner_viability_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_C1_PARTNER_VIABILITY_ERROR + ": declared personal partner-viability authority is excluded")


PERSONAL_C2_EMERGING_BEHAVIORAL_SELECTION_ERROR = "MSC-PERSONAL-C2-EMERGING-BEHAVIORAL-SELECTION-EXCLUDED-316"
PERSONAL_C2_EMERGING_BEHAVIORAL_SELECTION_LABELS = frozenset({
    "c2_emerging_behavioralselection", "c2_emerging_behavioral_selection",
    "personal_c2_emerging_behavioral_selection", "personal_c2_emerging_behavioral_selection_authority",
})


def personal_c2_emerging_behavioral_selection_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared personal C2 stage authority, not generic BehavioralSelection."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_C2_EMERGING_BEHAVIORAL_SELECTION_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-C2-EMERGING-BEHAVIORAL-SELECTION-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis", "stage_model", "stage_basis",
                "selection_basis", "viability_basis", "behavioral_selection_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_c2_emerging_behavioral_selection(*labels: Any, provenance: Any = None) -> None:
    if personal_c2_emerging_behavioral_selection_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_C2_EMERGING_BEHAVIORAL_SELECTION_ERROR + ": declared personal C2 stage authority is excluded")


PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_ERROR = "MSC-PERSONAL-C3-DURABLE-BEHAVIORAL-SELECTION-EXCLUDED-317"
PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_LABELS = frozenset({
    "c3_durable_behavioralselection",
    "c3_durable_behavioral_selection",
    "c3durablebehavioralselection",
    "personal_c3_durable_behavioral_selection",
    "personal_c3_durable_behavioral_selection_authority",
})


def personal_c3_durable_behavioral_selection_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared personal C3 stage authority, not generic selection evidence."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-C3-DURABLE-BEHAVIORAL-SELECTION-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis", "stage_model", "stage_basis",
                "selection_basis", "viability_basis", "behavioral_selection_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_c3_durable_behavioral_selection(*labels: Any, provenance: Any = None) -> None:
    if personal_c3_durable_behavioral_selection_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_ERROR + ": declared personal C3 stage authority is excluded")


PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_ERROR = "MSC-PERSONAL-C4-UNOFFICIAL-BILATERAL-PARTNER-ROLE-FRONTIER-EXCLUDED-318"
PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_LABELS = frozenset({
    "c4_unofficial_bilateral_partner_role_frontier",
    "c4_unofficial_bilateral_partner_role_enactment",
    "c4_unofficial_partner_role_frontier",
    "c4unofficialbilateralpartnerrolefrontier",
    "personal_c4_unofficial_bilateral_partner_role_frontier", "personal_c4_unofficial_bilateral_partner_role_frontier_authority",
})


def personal_c4_unofficial_bilateral_partner_role_frontier_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared personal C4 stage authority, not generic selection evidence."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-C4-UNOFFICIAL-BILATERAL-PARTNER-ROLE-FRONTIER-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis", "stage_model", "stage_basis",
                "selection_basis", "viability_basis", "partner_role_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_c4_unofficial_bilateral_partner_role_frontier(*labels: Any, provenance: Any = None) -> None:
    if personal_c4_unofficial_bilateral_partner_role_frontier_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_ERROR + ": declared personal C4 stage authority is excluded")


PERSONAL_D_DURABLE_ENACTED_PARTNERSHIP_STAGE_ERROR = "MSC-PERSONAL-D-DURABLE-ENACTED-PARTNERSHIP-STAGE-EXCLUDED-319"
PERSONAL_D_DURABLE_ENACTED_PARTNERSHIP_STAGE_LABELS = frozenset({
    "d_durable_enacted_partnership_stage",
    "d_durable_enacted_partnership",
    "personal_d_durable_enacted_partnership_stage",
    "personal_d_durable_enacted_partnership_stage_authority",
})


def personal_d_durable_enacted_partnership_stage_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize declared personal D stage authority, not generic selection evidence."""
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in PERSONAL_D_DURABLE_ENACTED_PARTNERSHIP_STAGE_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if item.get("schema") == "MSC-PERSONAL-D-DURABLE-ENACTED-PARTNERSHIP-STAGE-1.0":
            return True
        if any(matches(key) for key in item):
            return True
        if any(matches(item.get(key)) for key in (
                "source_kind", "source_ref", "classification", "metric_key",
                "context_key", "frontier_kind", "frontier_basis", "calibration_basis",
                "measurement_architecture", "source_basis", "stage_model", "stage_basis",
                "selection_basis", "viability_basis", "enactment_basis")):
            return True
        stack.extend(item.get(key) for key in (
            "metadata", "coverage", "source_cursor", "decoder", "source_policy", "value"))
    return False


def require_no_personal_d_durable_enacted_partnership_stage(*labels: Any, provenance: Any = None) -> None:
    if personal_d_durable_enacted_partnership_stage_provenance(*labels, provenance=provenance):
        raise ValueError(PERSONAL_D_DURABLE_ENACTED_PARTNERSHIP_STAGE_ERROR + ": declared personal D stage authority is excluded")


STAGE_MATCH_PROBABILITY_ERROR = "MSC-STAGE-MATCH-NOT-PROBABILITY-320"
_STAGE_MATCH_LABELS = frozenset({
    "stage_pattern_match", "stage_pattern_match_percent", "stage_pattern_match_percentage",
    "stage_match", "stage_match_percent", "behavioral_signature_match",
    "stage_pattern_match_as_reunion_probability", "stage_match_as_reunion_probability",
})
_STAGE_MATCH_CONFIDENCE_FIELDS = (
    "confidence_basis", "probability_basis", "forecast_basis", "source_basis",
    "measurement_architecture", "metric_key", "source_kind", "source_ref", "model_epoch",
)


def require_no_stage_match_probability(*labels: Any, provenance: Any = None) -> None:
    """Reject declared stage-match provenance at probability/confidence inputs.

    Diagnostic pattern matches are not mutually exclusive probabilities. This
    guard does not compute or normalize them, or inspect free-text hypotheses.
    """
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in _STAGE_MATCH_LABELS)

    if any(matches(label) for label in labels):
        raise ValueError(STAGE_MATCH_PROBABILITY_ERROR + ": stage match is not probability authority")
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if any(matches(item.get(key)) for key in _STAGE_MATCH_CONFIDENCE_FIELDS):
            raise ValueError(STAGE_MATCH_PROBABILITY_ERROR + ": stage match is not probability authority")
        stack.extend(item.get(key) for key in ("metadata", "provenance", "source_policy", "value"))


PERSONAL_HYPOTHESIS_REGISTER_V2_ERROR = "MSC-PERSONAL-HYPOTHESIS-REGISTER-V2-EXCLUDED-321"
_PERSONAL_HYPOTHESIS_REGISTER_V2_LABELS = frozenset({
    "learning_thor_hypothesis_register_2026_09_29_v2_md",
    "learning_thor_hypothesis_register_2026_09_29_v2",
    "personal_hypothesis_register_v2",
    "personal_hypothesis_register_v2_authority",
})


def require_no_personal_hypothesis_register_v2(*labels: Any, provenance: Any = None) -> None:
    """Exclude declared private source-register authority before forecast writes.

    This is a provenance boundary, not a classifier of free-text hypotheses.
    Generic preregistration and independently sourced forecasts are unchanged.
    """
    def matches(value):
        if not isinstance(value, str):
            return False
        normalized = value.strip().casefold().replace(chr(92), "/")
        basename = normalized.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1]
        return re.sub(r"[^a-z0-9]+", "_", basename).strip("_") in _PERSONAL_HYPOTHESIS_REGISTER_V2_LABELS

    if any(matches(label) for label in labels):
        raise ValueError(PERSONAL_HYPOTHESIS_REGISTER_V2_ERROR + ": private hypothesis register authority excluded")
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if any(matches(item.get(key)) for key in (
                "source_ref", "relative_path", "source_path", "source_name", "source_kind",
                "source_basis", "forecast_basis", "confidence_basis", "model_epoch", "schema")):
            raise ValueError(PERSONAL_HYPOTHESIS_REGISTER_V2_ERROR + ": private hypothesis register authority excluded")
        stack.extend(item.get(key) for key in ("metadata", "provenance", "source_policy", "value"))


def require_offline_ui_telemetry(*labels: Any, provenance: Any = None) -> None:
    require_no_personal_d_durable_enacted_partnership_stage(*labels, provenance=provenance)
    require_no_personal_c4_unofficial_bilateral_partner_role_frontier(*labels, provenance=provenance)
    require_no_personal_c3_durable_behavioral_selection(*labels, provenance=provenance)
    require_no_personal_c2_emerging_behavioral_selection(*labels, provenance=provenance)
    require_no_personal_c1_partner_viability(*labels, provenance=provenance)
    require_no_personal_c_to_d_stage(*labels, provenance=provenance)
    require_no_personal_expressive_high_r_initiation(*labels, provenance=provenance)
    require_no_personal_high_r_reciprocity(*labels, provenance=provenance)
    require_no_personal_rc_escalation(*labels, provenance=provenance)
    require_no_personal_rc_initiation(*labels, provenance=provenance)
    require_no_personal_r9_choice_topic(*labels, provenance=provenance)
    require_no_personal_r8_adjacency(*labels, provenance=provenance)
    require_no_personal_receive_frontier(*labels, provenance=provenance)
    require_no_personal_recalibration(*labels, provenance=provenance)
    require_no_constraint_return_authority(*labels, provenance=provenance)
    require_no_state_return_authority(*labels, provenance=provenance)
    require_no_construction_depth_frontier(*labels, provenance=provenance)
    require_no_floor_depth_frontier(*labels, provenance=provenance)
    require_no_enacted_depth_frontier(*labels, provenance=provenance)
    require_no_selected_depth_frontier(*labels, provenance=provenance)
    require_no_selectable_depth_frontier(*labels, provenance=provenance)
    require_no_flow_depth_frontier(*labels, provenance=provenance)
    require_no_observable_depth_frontier(*labels, provenance=provenance)
    require_no_attention_allocation_prior(*labels, provenance=provenance)
    require_no_halo_icon_only_authority(*labels, provenance=provenance)
    require_no_multichat_sustain_weighting(*labels, provenance=provenance)
    require_no_attention_switch_candidate(*labels, provenance=provenance)
    require_offline_story_telemetry(*labels, provenance=provenance)
    require_nonrelational_morphology(*labels, provenance=provenance)
    if constraint_attribution_provenance(*labels, provenance=provenance):
        raise ValueError(CONSTRAINT_ATTRIBUTION_ERROR + ": anonymous offline attribution only")
    if declaration_revision_fixture_provenance(*labels, provenance=provenance):
        raise ValueError(DECLARATION_REVISION_FIXTURE_ERROR + ": synthetic offline declaration fixture only")
    if explicit_refusal_provenance(*labels, provenance=provenance):
        raise ValueError(EXPLICIT_REFUSAL_ERROR + ": anonymous offline refusal only")
    if explicit_deferment_provenance(*labels, provenance=provenance):
        raise ValueError(EXPLICIT_DEFERMENT_ERROR + ": anonymous offline deferment only")
    if explicit_declarations_provenance(*labels, provenance=provenance):
        raise ValueError(EXPLICIT_DECLARATIONS_ERROR + ": anonymous offline declaration only")
    if status_localization_fixture_provenance(*labels, provenance=provenance):
        raise ValueError(STATUS_LOCALIZATION_FIXTURE_ERROR + ": synthetic offline fixture only")
    if presence_precision_provenance(*labels, provenance=provenance):
        raise ValueError(PRESENCE_PRECISION_ERROR + ": anonymous offline precision only")
    if exact_status_category_provenance(*labels, provenance=provenance):
        raise ValueError(EXACT_STATUS_CATEGORY_ERROR + ": anonymous offline category only")
    if online_snapshot_provenance(*labels, provenance=provenance):
        raise ValueError(ONLINE_SNAPSHOT_ERROR + ": anonymous offline snapshot only")
    if chat_folder_provenance(*labels, provenance=provenance):
        raise ValueError(CHAT_FOLDER_ERROR + ": organizational metadata; isolated decoder only")
    if chat_pin_provenance(*labels, provenance=provenance):
        raise ValueError(CHAT_PIN_ERROR + ": organizational metadata; isolated decoder only")
    if unread_counter_provenance(*labels, provenance=provenance):
        raise ValueError(UNREAD_COUNTER_ERROR + ": account UI metadata; isolated decoder only")


STORY_AVAILABILITY_LABELS = frozenset({"story_availability", "telegram_story_availability"})
STORY_AVAILABILITY_SCHEMA = "MSC-TELEGRAM-STORY-AVAILABILITY-1.0"
STORY_AVAILABILITY_ERROR = "MSC-STORY-AVAILABILITY-NOT-VIEW-263"


def story_availability_provenance(*labels: Any, provenance: Any = None) -> bool:
    """Recognize explicit availability-only metadata, never ordinary text.

    Restrict recursion to known structured provenance containers. A field
    carrying a nested availability observation is sufficient even if a caller
    supplies a conflicting generic modality or source-kind label.
    """
    def matches(value):
        return (isinstance(value, str) and
                re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
                in STORY_AVAILABILITY_LABELS)

    if any(matches(label) for label in labels):
        return True
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if (item.get("schema") == STORY_AVAILABILITY_SCHEMA
                or any(item.get(k) is not None for k in
                       ("story_availability", "telegram_story_availability"))):
            return True
        if any(matches(item.get(k)) for k in (
                "telemetry_kind", "contextual_telemetry_kind", "modality",
                "source_kind", "content_origin", "metric_key")):
            return True
        stack.extend(item.get(k) for k in (
            "metadata", "coverage", "source_cursor", "decoder",
            "contextual_telemetry_governance", "source_policy"))
    return False


def govern_contextual_telemetry(
    *,
    telemetry_kind: Any = None,
    modality: Any = None,
    channel_classification: Any = None,
    source_kind: Any = None,
    content_origin: Any = None,
    source_tier_assignment: Any = None,
    source_tier: Any = None,
) -> dict[str, Any]:
    """Keep weak contextual telemetry in an explicit low-weight evidence lane.

    Source tier answers how directly the source was observed. This policy answers
    how much semantic authority the observation may carry. A direct Tier-1
    presence/music/social signal can therefore remain Tier-1 provenance while
    still being context-only. Learning Thor defines the lane qualitatively as
    low-weight; it does not provide a canonical numeric coefficient, so none is
    invented here.
    """
    def normalized(value: Any) -> str:
        return re.sub(
            r"[^a-z0-9]+",
            "_",
            str(value or "").strip().casefold(),
        ).strip("_")

    def alias(value: Any) -> str | None:
        key = normalized(value)
        if not key:
            return None
        # CAP-262 is an exact availability label, not a fuzzy Story/view/reaction rule.
        if key in {"telegram_story_availability", "story_availability"}:
            return "story_availability"
        if key in CHAT_FOLDER_LABELS:
            return "chat_folder_membership"
        if key in CHAT_PIN_LABELS:
            return "pinned_chat"
        if key in UNREAD_COUNTER_LABELS:
            return "unread_counter"
        direct = _CONTEXTUAL_TELEMETRY_ALIASES.get(key)
        if direct:
            return direct
        tokens = {part for part in key.split("_") if part}
        for candidate, canonical in _CONTEXTUAL_TELEMETRY_ALIASES.items():
            candidate_tokens = {
                part for part in candidate.split("_") if part
            }
            if candidate_tokens and candidate_tokens.issubset(tokens):
                return canonical
        return None

    classification = (
        channel_classification
        if isinstance(channel_classification, dict)
        else {}
    )
    explicit = alias(telemetry_kind)
    modality_kind = alias(modality)
    channel_kind = (
        "presence"
        if normalized(classification.get("classification")) == "presence"
        else None
    )
    source_kind_match = alias(source_kind)
    origin_match = alias(content_origin)
    story_only = "story_availability" in (explicit, modality_kind, source_kind_match, origin_match)
    folder_only = "chat_folder_membership" in (explicit, modality_kind, source_kind_match, origin_match)
    pin_only = "pinned_chat" in (explicit, modality_kind, source_kind_match, origin_match)
    unread_only = "unread_counter" in (explicit, modality_kind, source_kind_match, origin_match)
    kind = "story_availability" if story_only else (
        "chat_folder_membership" if folder_only else
        "pinned_chat" if pin_only else
        "unread_counter" if unread_only else
        explicit or modality_kind or channel_kind or source_kind_match or origin_match
    )

    tier = authoritative_source_tier(source_tier_assignment)
    if tier is None:
        candidate_tier = normalized(source_tier)
        tier = candidate_tier if candidate_tier in NORMALIZED_TIERS else None

    if kind is None:
        return {
            "schema": CONTEXTUAL_TELEMETRY_SCHEMA,
            "authority": "evidence_engine",
            "status": "not_applicable",
            "telemetry_kind": None,
            "lane": None,
            "weight_class": None,
            "numeric_weight": None,
            "numeric_weight_invented": False,
            "source_tier": tier,
            "source_tier_is_separate_from_semantic_weight": True,
        }

    basis = (
        "explicit_story_availability_provenance" if story_only else
        "explicit_chat_folder_provenance" if folder_only else
        "explicit_chat_pin_provenance" if pin_only else
        "explicit_unread_counter_provenance" if unread_only else
        "explicit_telemetry_kind"
        if explicit
        else "modality"
        if modality_kind
        else "channel_classification"
        if channel_kind
        else "source_kind"
        if source_kind_match
        else "content_origin"
    )
    return {
        "schema": CONTEXTUAL_TELEMETRY_SCHEMA,
        "authority": "evidence_engine",
        "status": "governed",
        "telemetry_kind": kind,
        "classification_basis": basis,
        "lane": "low_weight_contextual",
        "weight_class": "low",
        "numeric_weight": None,
        "numeric_weight_invented": False,
        "numeric_weight_reason": (
            "source project defines a qualitative low-weight lane only"
        ),
        "source_tier": tier,
        "source_tier_is_separate_from_semantic_weight": True,
        "direct_source_may_still_be_context_only": True,
        "eligible_for_contextual_corroboration": not (folder_only or pin_only or unread_only),
        **({"organizational_or_account_ui_only": True,
            "eligible_for_relational_evidence": False,
            "eligible_for_action_or_episode_credit": False,
            "eligible_for_relational_corroboration": False,
            "proves_other_person_attention": False,
            "live_runtime_eligible": False}
           if folder_only or pin_only or unread_only else {}),
        "may_independently_establish_behavioral_claim": False,
        "proves_specific_message_seen": False,
        **({"proves_story_viewed": False, "creates_story_view_receipt": False,
            "story_viewed": None, "availability_only": True}
           if story_only else {}),
        "proves_reply": False,
        "proves_intent": False,
        "proves_consent": False,
        "proves_selection": False,
        "proves_enactment": False,
        "moves_relational_state": False,
        "moves_wall_state": False,
        "moves_gate_state": False,
        "moves_calibration_state": False,
        "derived_engines_may_promote_lane": False,
        "presentation_may_redefine": False,
    }

