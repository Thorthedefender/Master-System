"""Deterministic interaction decoder for the Relational Calibration Node.

This module implements the source/UI/time rules from Learning Thor's Telegram
Decoder without pretending to solve semantic interpretation. It consumes
structured observations produced by Ingest/Learning or owner review.

It deliberately does NOT infer attraction, hidden intent, consent, or partner
selection from UI metadata or timing.
"""
from __future__ import annotations

import datetime
import re
from typing import Any, Iterable

from services.ingest.msc_source_tier import (
    STORY_AVAILABILITY_ERROR, story_availability_provenance, require_offline_ui_telemetry,
    require_no_attention_switch_candidate,
    require_no_multichat_sustain_weighting,
    require_no_halo_icon_only_authority,
    require_no_attention_allocation_prior,
    require_no_observable_depth_frontier,
    require_no_flow_depth_frontier,
    require_no_selectable_depth_frontier,
    require_no_selected_depth_frontier,
    require_no_enacted_depth_frontier, require_no_floor_depth_frontier,
    require_no_construction_depth_frontier,
    require_no_state_return_authority,
    require_no_constraint_return_authority,
    require_no_personal_recalibration,
    require_no_personal_receive_frontier,
    require_no_personal_r8_adjacency,
    require_no_personal_r9_choice_topic,
    require_no_personal_rc_initiation,
    require_no_personal_rc_escalation,
    require_no_personal_high_r_reciprocity,
    require_no_personal_expressive_high_r_initiation,
    require_no_personal_c_to_d_stage,
    require_no_personal_c1_partner_viability,
    require_no_personal_c2_emerging_behavioral_selection,
    require_no_personal_c3_durable_behavioral_selection,
    require_no_personal_c4_unofficial_bilateral_partner_role_frontier,
    require_no_personal_d_durable_enacted_partnership_stage,
)

SCHEMA = "MSC-INTERACTION-DECODER-1.0"
TEXT_CORRECTION_SCHEMA = "MSC-TEXT-CORRECTION-SEQUENCE-1.0"
TELEGRAM_DELIVERY_SCHEMA = "MSC-TELEGRAM-DELIVERY-1.0"
TELEGRAM_SEEN_SCHEMA = "MSC-TELEGRAM-SEEN-1.0"
TELEGRAM_REPLY_TARGET_SCHEMA = "MSC-TELEGRAM-REPLY-TARGET-1.0"
TELEGRAM_ADJACENCY_SCHEMA = "MSC-TELEGRAM-AMBIGUOUS-ADJACENCY-1.0"
CHANNEL_CLASSIFICATION_SCHEMA = "MSC-CHANNEL-CLASSIFICATION-1.0"
TELEGRAM_EXPOSURE_SCHEMA = "MSC-TELEGRAM-EXPOSURE-1.0"
TELEGRAM_PRESENCE_SCHEMA = "MSC-TELEGRAM-PRESENCE-1.0"
TELEGRAM_STORY_AVAILABILITY_SCHEMA = "MSC-TELEGRAM-STORY-AVAILABILITY-1.0"


def _dt(value: str | None) -> datetime.datetime | None:
    if not value:
        return None
    text = str(value).strip()
    try:
        return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None



def _edit_distance(left: str, right: str) -> int:
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, lch in enumerate(left, start=1):
        current = [i]
        for j, rch in enumerate(right, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[j] + 1,
                    previous[j - 1] + (lch != rch),
                )
            )
        previous = current
    return previous[-1]


def _replacement_case(
    original_token: str,
    replacement_token: str,
) -> str:
    if original_token.islower():
        return replacement_token.lower()
    if original_token.isupper():
        return replacement_token.upper()
    if original_token.istitle():
        return replacement_token.capitalize()
    return replacement_token


def decode_text_correction_sequence(
    prior: dict[str, Any],
    current: dict[str, Any],
) -> dict[str, Any]:
    """Decode a narrow adjacent source-text correction without rewriting source."""
    if not isinstance(prior, dict) or not isinstance(current, dict):
        raise ValueError("correction sequence members must be objects")

    prior_text = (
        prior.get("raw_text")
        if isinstance(prior.get("raw_text"), str)
        else prior.get("text")
        if isinstance(prior.get("text"), str)
        else None
    )
    current_text = (
        current.get("raw_text")
        if isinstance(current.get("raw_text"), str)
        else current.get("text")
        if isinstance(current.get("text"), str)
        else None
    )
    prior_key = str(
        prior.get("observation_key") or prior.get("message_key") or ""
    ).strip()
    current_key = str(
        current.get("observation_key") or current.get("message_key") or ""
    ).strip()
    prior_speaker = str(prior.get("speaker_label") or "").strip()
    current_speaker = str(current.get("speaker_label") or "").strip()
    prior_channel = str(prior.get("channel") or "").strip()
    current_channel = str(current.get("channel") or "").strip()

    base = {
        "schema": TEXT_CORRECTION_SCHEMA,
        "established": False,
        "classification": "not_established",
        "interpretation_status": "none",
        "confidence": 0.0,
        "prior_message_key": prior_key or None,
        "correction_message_key": current_key or None,
        "normalized_interpretation": None,
        "normalization_schema": None,
        "target_span": None,
        "basis": {
            "adjacent_messages": True,
            "same_speaker": bool(
                prior_speaker
                and current_speaker
                and prior_speaker.casefold()
                == current_speaker.casefold()
            ),
            "same_channel": bool(
                not prior_channel
                or not current_channel
                or prior_channel.casefold()
                == current_channel.casefold()
            ),
        },
        "authority": {
            "raw_messages_preserved": True,
            "raw_message_superseded": False,
            "normalized_interpretation_is_separate": True,
            "independent_relational_evidence": True,
            "semantic_relational_state_mutated": False,
        },
    }
    if prior_text is None or current_text is None:
        return base
    if not base["basis"]["same_speaker"] or not base["basis"]["same_channel"]:
        return base

    explicit_target = str(
        current.get("correction_of_message_key")
        or current.get("correction_of")
        or ""
    ).strip()
    explicit = bool(explicit_target and explicit_target == prior_key)
    stripped_current = current_text.strip()
    marker_explicit = bool(
        stripped_current.startswith("*")
        and stripped_current[1:].strip()
    )

    prior_time = _dt(prior.get("event_time"))
    current_time = _dt(current.get("event_time"))
    seconds_apart = None
    if prior_time is not None and current_time is not None:
        try:
            seconds_apart = (current_time - prior_time).total_seconds()
        except TypeError:
            seconds_apart = None
    tight_time = bool(
        seconds_apart is not None
        and 0 <= seconds_apart <= 120
    )
    base["basis"]["seconds_apart"] = seconds_apart
    base["basis"]["tight_time_window"] = tight_time

    correction_token = (
        stripped_current[1:].strip()
        if marker_explicit
        else stripped_current
    )
    prior_match = re.search(r"(\S+)$", prior_text.rstrip())
    single_token = bool(
        correction_token
        and len(correction_token.split()) == 1
        and len(correction_token) <= 64
    )
    target_token = prior_match.group(1) if prior_match else ""
    prior_token_count = len(prior_text.strip().split())
    distance = (
        _edit_distance(
            target_token.casefold(),
            correction_token.casefold(),
        )
        if target_token and single_token
        else None
    )
    likely_token = bool(
        not explicit
        and not marker_explicit
        and tight_time
        and single_token
        and prior_token_count >= 2
        and target_token
        and distance is not None
        and 1 <= distance <= 2
    )
    if not explicit and not marker_explicit and not likely_token:
        return base

    replacement = (
        _replacement_case(target_token, correction_token)
        if target_token
        else correction_token
    )
    normalized = (
        prior_text[:prior_match.start(1)] + replacement
        if prior_match is not None
        else None
    )
    reviewed_normalized = current.get("normalized_sequence_text")
    if isinstance(reviewed_normalized, str):
        normalized = reviewed_normalized

    if explicit or marker_explicit:
        classification = "explicit_source_correction"
        status = "explicit"
        confidence = 1.0
    else:
        classification = "likely_token_correction"
        status = "likely_unconfirmed"
        confidence = 0.9 if seconds_apart == 0 else 0.8

    return {
        **base,
        "established": True,
        "classification": classification,
        "interpretation_status": status,
        "confidence": confidence,
        "normalized_interpretation": normalized,
        "normalization_schema": (
            "MSC-TEXT-CORRECTION-NORMALIZATION-1.0"
            if normalized is not None
            else None
        ),
        "target_span": (
            {
                "kind": "final_token",
                "original": target_token,
                "replacement": correction_token,
                "edit_distance": distance,
            }
            if target_token
            else None
        ),
        "basis": {
            **base["basis"],
            "explicit_link": explicit,
            "asterisk_marker": marker_explicit,
            "single_token_repair": single_token,
            "prior_token_count": prior_token_count,
            "edit_distance": distance,
            "source_reviewed_normalization": isinstance(
                reviewed_normalized,
                str,
            ),
        },
        "authority": {
            **base["authority"],
            "independent_relational_evidence": False,
            "raw_message_superseded": False,
        },
    }



def decode_seen_receipts(
    *,
    sent_at: str | None = None,
    reply_at: str | None = None,
    seen_at: str | None = None,
    seen_by: str | None = None,
    seen_receipts: list[dict[str, Any]] | None = None,
    seen_timezone: str | None = None,
    raw_seen_label: str | None = None,
    source_confidence: str | None = None,
) -> dict[str, Any]:
    """Decode message-specific Telegram read receipts independently of presence."""
    raw_receipts: list[dict[str, Any]] = []
    if seen_receipts is not None:
        if not isinstance(seen_receipts, list):
            raise ValueError("seen_receipts must be a list")
        raw_receipts.extend(seen_receipts)
    elif seen_at or seen_by or raw_seen_label:
        raw_receipts.append(
            {
                "seen_at": seen_at,
                "seen_by": seen_by,
                "seen_timezone": seen_timezone,
                "raw_seen_label": raw_seen_label,
                "source_confidence": source_confidence,
            }
        )

    sent_time = _dt(sent_at)
    reply_time = _dt(reply_at)
    receipts: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_receipts, start=1):
        if not isinstance(raw, dict):
            raise ValueError("seen receipt entries must be objects")
        timestamp = str(raw.get("seen_at") or "").strip()
        viewer = str(
            raw.get("seen_by")
            or raw.get("viewer")
            or raw.get("viewer_label")
            or ""
        ).strip() or None
        timezone = str(
            raw.get("seen_timezone")
            or raw.get("timezone")
            or seen_timezone
            or ""
        ).strip() or None
        raw_label = str(
            raw.get("raw_seen_label")
            or raw.get("raw_label")
            or raw_seen_label
            or ""
        ).strip() or None
        confidence = str(
            raw.get("source_confidence")
            or source_confidence
            or ""
        ).strip() or None

        parsed = _dt(timestamp)
        if parsed is None:
            raise ValueError(
                "SeenAt requires an ISO timestamp when read telemetry exists"
            )
        has_offset = parsed.utcoffset() is not None
        if sent_time is not None:
            comparable = (
                (sent_time.utcoffset() is None)
                == (parsed.utcoffset() is None)
            )
            if comparable and parsed < sent_time:
                raise ValueError("SeenAt cannot precede SentAt")
        if reply_time is not None:
            comparable = (
                (reply_time.utcoffset() is None)
                == (parsed.utcoffset() is None)
            )
            if comparable and parsed > reply_time:
                raise ValueError("SeenAt cannot follow ReplyAt")
        precision = (
            "exact"
            if has_offset or timezone
            else "exact_clock_timezone_unresolved"
        )
        receipts.append(
            {
                "receipt_index": index,
                "seen_by": viewer,
                "seen_at": timestamp,
                "seen_timezone": timezone,
                "seen_precision": precision,
                "raw_seen_label": raw_label,
                "source_confidence": confidence,
                "message_specific": True,
                "presence_derived": False,
                "checkmark_derived": False,
            }
        )

    aware_seen_times = []
    naive_seen_times = []
    for item in receipts:
        parsed = _dt(item["seen_at"])
        if parsed is None:
            continue
        pair = (parsed, item["seen_at"])
        if parsed.utcoffset() is None:
            naive_seen_times.append(pair)
        else:
            aware_seen_times.append(pair)
    if aware_seen_times and naive_seen_times:
        earliest_seen_at = None
        earliest_seen_precision = "mixed_timezone_unresolved"
    else:
        seen_times = aware_seen_times or naive_seen_times
        earliest_seen_at = (
            min(seen_times, key=lambda pair: pair[0])[1]
            if seen_times
            else None
        )
        earliest_seen_precision = (
            "exact"
            if aware_seen_times
            else (
                "exact_clock_timezone_unresolved"
                if naive_seen_times
                else "unknown"
            )
        )
    viewers = [
        item["seen_by"]
        for item in receipts
        if item.get("seen_by")
    ]
    return {
        "schema": TELEGRAM_SEEN_SCHEMA,
        "platform": "telegram",
        "receipts": receipts,
        "receipt_count": len(receipts),
        "seen_by": viewers,
        "earliest_seen_at": earliest_seen_at,
        "earliest_seen_precision": earliest_seen_precision,
        "exact_message_seen": bool(receipts),
        "multi_viewer": len(receipts) > 1,
        "message_specific": True,
        "presence_derived": False,
        "checkmark_derived": False,
        "seen_implies_reply": False,
        "read_receipt_moves_relational_state": False,
    }



def decode_channel_classification(
    channel: str | None = None,
    *,
    channel_type: str | None = None,
    participant_count: int | None = None,
    private_group: bool | None = None,
    big_group: bool | None = None,
    presence_only: bool | None = None,
    source_confidence: str | None = None,
) -> dict[str, Any]:
    """Classify source-declared channel topology without inventing exposure.

    Channel topology is contextual evidence. Even an explicitly classified
    direct DM does not prove that the message was seen, replied to, welcomed,
    or relationally consequential. Generic group labels remain unresolved
    unless the source explicitly distinguishes private-group from big-group.
    """
    raw_channel = str(channel or "").strip() or None
    declared_type = str(channel_type or "").strip() or None
    confidence = str(source_confidence or "").strip() or None

    count = None
    if participant_count is not None:
        if isinstance(participant_count, bool):
            raise ValueError("participant_count must be a positive integer")
        try:
            count = int(participant_count)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "participant_count must be a positive integer"
            ) from exc
        if count < 1:
            raise ValueError("participant_count must be a positive integer")

    if private_group is True and big_group is True:
        raise ValueError(
            "channel cannot be both private_group and big_group"
        )
    if presence_only is True and (
        private_group is True or big_group is True
    ):
        raise ValueError(
            "presence-only telemetry cannot also be a group channel"
        )

    aliases = {
        "dm": "direct_dm",
        "direct_dm": "direct_dm",
        "direct_message": "direct_dm",
        "telegram_dm": "direct_dm",
        "private_group": "private_group",
        "private_chat_group": "private_group",
        "small_private_group": "private_group",
        "big_group": "big_group",
        "large_group": "big_group",
        "public_group": "big_group",
        "presence": "presence",
        "presence_only": "presence",
        "online_status": "presence",
        "last_seen": "presence",
        "group": "group_unspecified",
        "telegram_group": "group_unspecified",
        "group_unspecified": "group_unspecified",
    }

    def normalized(value: str | None) -> str | None:
        if not value:
            return None
        return re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_")

    declared_key = normalized(declared_type)
    channel_key = normalized(raw_channel)
    declared_class = aliases.get(declared_key or "")
    raw_class = aliases.get(channel_key or "")

    if presence_only is True:
        classification = "presence"
        basis = "explicit_presence_only"
    elif big_group is True:
        classification = "big_group"
        basis = "explicit_big_group_flag"
    elif private_group is True:
        classification = "private_group"
        basis = "explicit_private_group_flag"
    elif declared_class:
        classification = declared_class
        basis = "explicit_channel_type"
    elif raw_class:
        classification = raw_class
        basis = "canonical_channel_label"
    else:
        classification = "unknown"
        basis = "insufficient_source_metadata"

    if (
        declared_class
        and raw_class
        and declared_class != raw_class
        and "group_unspecified" not in {declared_class, raw_class}
    ):
        raise ValueError(
            "declared channel type conflicts with canonical channel label"
        )

    topology_known = classification not in {
        "unknown",
        "group_unspecified",
    }
    return {
        "schema": CHANNEL_CLASSIFICATION_SCHEMA,
        "platform": "telegram",
        "classification": classification,
        "raw_channel": raw_channel,
        "declared_channel_type": declared_type,
        "participant_count": count,
        "source_confidence": confidence,
        "classification_basis": basis,
        "topology_known": topology_known,
        "is_direct_dm": classification == "direct_dm",
        "is_group": classification in {
            "private_group",
            "big_group",
            "group_unspecified",
        },
        "is_private_group": classification == "private_group",
        "is_big_group": classification == "big_group",
        "is_presence_only": classification == "presence",
        "group_size_inferred_from_participant_count": False,
        "channel_classification_proves_specific_exposure": False,
        "channel_classification_proves_seen": False,
        "channel_classification_proves_reply": False,
        "channel_classification_proves_intent": False,
        "channel_classification_proves_consent": False,
        "channel_classification_moves_relational_state": False,
    }



def decode_exposure_context(
    channel_classification: dict[str, Any],
    *,
    target_label: str | None = None,
    seen_by: list[str] | None = None,
    group_activity_observed: bool | None = None,
    source_confidence: str | None = None,
) -> dict[str, Any]:
    """Resolve viewer-specific exposure without promoting group co-presence.

    A message existing in a group, even a known big group, establishes channel
    context and group activity only. Specific exposure requires viewer-specific
    source evidence such as an exact read receipt naming that viewer.
    """
    if not isinstance(channel_classification, dict):
        raise ValueError("channel_classification must be an object")
    classification = str(
        channel_classification.get("classification") or "unknown"
    ).strip() or "unknown"
    target = str(target_label or "").strip() or None
    confidence = str(source_confidence or "").strip() or None

    viewers: list[str] = []
    for value in seen_by or []:
        clean = str(value or "").strip()
        if clean and clean.casefold() not in {
            item.casefold() for item in viewers
        }:
            viewers.append(clean)

    target_seen = bool(
        target
        and any(
            viewer.casefold() == target.casefold()
            for viewer in viewers
        )
    )
    viewer_specific = bool(viewers)
    group_activity = bool(
        group_activity_observed is True
        or classification in {
            "private_group",
            "big_group",
            "group_unspecified",
        }
    )

    if target_seen:
        state = "target_specific_exposure_established"
        basis = "viewer_specific_read_evidence"
    elif classification == "big_group":
        state = "big_group_specific_exposure_unresolved"
        basis = "big_group_context_without_target_view_evidence"
    elif classification in {"private_group", "group_unspecified"}:
        state = "group_specific_exposure_unresolved"
        basis = "group_context_without_target_view_evidence"
    elif classification == "direct_dm":
        state = "direct_channel_exposure_unresolved"
        basis = "direct_channel_without_target_view_evidence"
    elif classification == "presence":
        state = "presence_context_only"
        basis = "presence_is_not_message_exposure"
    else:
        state = "exposure_unknown"
        basis = "insufficient_source_metadata"

    return {
        "schema": TELEGRAM_EXPOSURE_SCHEMA,
        "platform": "telegram",
        "state": state,
        "basis": basis,
        "channel_classification": classification,
        "target_label": target,
        "recipient_scope": (
            "single_counterpart"
            if classification == "direct_dm"
            else "multi_party"
            if classification in {
                "private_group",
                "big_group",
                "group_unspecified",
            }
            else "presence_context"
            if classification == "presence"
            else "unknown"
        ),
        "specific_recipient_channel_established": (
            classification == "direct_dm"
        ),
        "viewer_specific_exposure_labels": viewers,
        "viewer_specific_exposure_established": viewer_specific,
        "target_specific_exposure_established": target_seen,
        "group_activity_observed": group_activity,
        "source_confidence": confidence,
        "big_group_presence_proves_specific_exposure": False,
        "group_activity_proves_specific_exposure": False,
        "channel_membership_proves_specific_exposure": False,
        "direct_dm_specificity_proves_seen": False,
        "direct_dm_specificity_proves_reply": False,
        "presence_proves_specific_message_seen": False,
        "specific_exposure_requires_viewer_evidence": True,
        "exposure_proves_reply": False,
        "exposure_proves_intent": False,
        "exposure_proves_consent": False,
        "exposure_moves_relational_state": False,
    }


CROSS_CHAT_REPLY_CONFLICT = "MSC-CROSS-CHAT-REPLY-EXCLUDED-284"
_CROSS_CHAT_DERIVED_LABELS = frozenset({
    "derived", "candidate", "derived_cross_chat_link",
    "strong_derived_cross_chat_link", "candidate_cross_chat_link",
    "derived_referent", "derived_referent_cross_chat_link",
    "cross_chat_inference", "cross_chat_derived",
})


def require_cross_chat_reply_separation(record: dict[str, Any]) -> None:
    """Reject explicit derived-only provenance mixed with formal reply claims.

    A derived referent is not source-native reply metadata. A separately
    observed formal reply belongs in its own independently sourced record.
    Only structured declarations are inspected; no text or identity inference.
    """
    def normalize(value):
        if not isinstance(value, str):
            return ""
        return re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_")

    labels = (record.get("cross_chat_link"), record.get("reply_target_basis"),
              record.get("referent_basis"))
    declared = any(normalize(value) in _CROSS_CHAT_DERIVED_LABELS
                   for value in labels)
    # A candidate antecedent alone is separate data, not a formal claim.
    # Without explicit source metadata, do not allow a legacy reply alias
    # on that same record to manufacture formal evidence.
    candidate = record.get("candidate_cross_chat_antecedent") is not None
    if not declared and not (candidate and record.get("explicit_reply_metadata") is not True):
        return
    nested = record.get("reply_target")
    if not isinstance(nested, dict):
        nested = {}
    claim = (
        any(record.get(key) for key in (
            "formal_reply_target", "reply_to", "reply_target_message_key",
            "formal_reply", "explicit_reply_metadata",
            "formal_reply_is_direct_evidence", "response_linkage_established",
            "directed_target_established"))
        or normalize(record.get("response_mode")) == "formal_reply"
        or any(nested.get(key) for key in (
            "established", "formal_reply", "explicit_reply_metadata",
            "formal_reply_is_direct_evidence", "response_linkage_established",
            "directed_target_established", "target_message_resolved"))
    )
    if claim:
        raise ValueError(CROSS_CHAT_REPLY_CONFLICT +
                         ": derived referent cannot establish formal reply")


def decode_reply_target(
    *,
    formal_reply: bool | None = None,
    target_descriptor: str | None = None,
    target_label: str | None = None,
    target_time_label: str | None = None,
    target_message_key: str | None = None,
    target_event_time: str | None = None,
    raw_reply_descriptor: str | None = None,
    source_confidence: str | None = None,
    explicit_reply_metadata: bool | None = None,
) -> dict[str, Any]:
    """Decode explicit Telegram reply linkage without using adjacency.

    A reply target is direct evidence only when the source explicitly carries
    reply metadata. A nearby message, a target label, or chronological order
    never manufactures a formal reply target.
    """
    descriptor = str(target_descriptor or "").strip() or None
    label = str(target_label or "").strip() or None
    time_label = str(target_time_label or "").strip() or None
    message_key = str(target_message_key or "").strip() or None
    event_time = str(target_event_time or "").strip() or None
    raw_descriptor = str(
        raw_reply_descriptor or target_descriptor or ""
    ).strip() or None
    confidence = str(source_confidence or "").strip() or None

    formal = formal_reply is True
    if explicit_reply_metadata is None:
        metadata_present = bool(formal and (descriptor or label or message_key))
    else:
        metadata_present = bool(explicit_reply_metadata)

    if metadata_present and not formal:
        raise ValueError(
            "explicit Telegram reply metadata requires formal_reply=true"
        )
    if formal and not (descriptor or label or message_key):
        raise ValueError(
            "formal Telegram reply requires an explicit target descriptor"
        )
    if event_time and _dt(event_time) is None:
        raise ValueError("reply target event time must be an ISO timestamp")

    established = bool(
        formal
        and metadata_present
        and (descriptor or label or message_key)
    )
    resolution = (
        "message_key"
        if established and message_key
        else "target_label_or_descriptor"
        if established
        else "unresolved"
    )
    return {
        "schema": TELEGRAM_REPLY_TARGET_SCHEMA,
        "platform": "telegram",
        "established": established,
        "formal_reply": formal,
        "explicit_reply_metadata": metadata_present,
        "target_descriptor": descriptor,
        "target_label": label,
        "target_time_label": time_label,
        "target_message_key": message_key,
        "target_event_time": event_time,
        "target_resolution": resolution,
        "target_message_resolved": bool(established and message_key),
        "raw_reply_descriptor": raw_descriptor,
        "source_confidence": confidence,
        "formal_reply_is_direct_evidence": established,
        "response_linkage_established": established,
        "directed_target_established": established,
        "adjacency_inferred": False,
        "adjacency_can_establish_reply_target": False,
        "cross_chat_inference_is_formal_reply": False,
        "reply_target_proves_semantic_intent": False,
        "reply_target_proves_consent": False,
        "reply_target_moves_relational_state": False,
    }



def decode_ambiguous_adjacency(
    *,
    current_message_key: str | None = None,
    adjacent_prior_message_keys: list[str] | None = None,
    source_confidence: str | None = None,
) -> dict[str, Any]:
    """Preserve adjacency candidates without manufacturing a reply target."""
    current_key = str(current_message_key or "").strip() or None
    if adjacent_prior_message_keys is None:
        raw_candidates: list[str] = []
    elif isinstance(adjacent_prior_message_keys, list):
        raw_candidates = adjacent_prior_message_keys
    else:
        raise ValueError("adjacent_prior_message_keys must be a list")

    candidates: list[str] = []
    seen: set[str] = set()
    for value in raw_candidates:
        key = str(value or "").strip()
        if not key or key == current_key or key in seen:
            continue
        seen.add(key)
        candidates.append(key)

    if len(candidates) >= 2:
        state = "ambiguous_multiple_adjacent_candidates"
        ambiguous = True
    elif len(candidates) == 1:
        state = "single_adjacent_candidate_unresolved"
        ambiguous = False
    else:
        state = "no_adjacent_candidate"
        ambiguous = False

    return {
        "schema": TELEGRAM_ADJACENCY_SCHEMA,
        "platform": "telegram",
        "current_message_key": current_key,
        "adjacent_prior_message_keys": candidates,
        "candidate_count": len(candidates),
        "state": state,
        "ambiguous": ambiguous,
        "selected_target_message_key": None,
        "target_message_resolved": False,
        "response_linkage_established": False,
        "directed_target_established": False,
        "formal_reply_is_direct_evidence": False,
        "adjacency_observed": bool(candidates),
        "adjacency_inferred_as_reply": False,
        "adjacency_can_establish_reply_target": False,
        "requires_explicit_reply_metadata": True,
        "source_confidence": (
            str(source_confidence or "").strip() or None
        ),
        "semantic_intent_inferred": False,
        "consent_inferred": False,
        "relational_state_mutated": False,
    }


def decode_delivery_state(
    *,
    checkmarks: int | None = None,
    ui_signal: str | None = None,
    exact_seen_at: str | None = None,
    read_receipt_seen: bool = False,
    reply_at: str | None = None,
) -> dict[str, Any]:
    """Decode Telegram checkmark state without rewriting what was visible.

    A later reply or exact read receipt may establish eventual exposure, but it
    never changes the checkmark state that was observed in the screenshot.
    """
    signal = str(ui_signal or "").strip() or None
    if signal not in {None, "✓", "✓✓"}:
        raise ValueError(
            "Telegram delivery_ui_signal must be ✓, ✓✓, or null"
        )
    signal_count = (
        1 if signal == "✓"
        else 2 if signal == "✓✓"
        else None
    )

    count = None
    if checkmarks is not None:
        if isinstance(checkmarks, bool):
            raise ValueError("checkmarks must be 1, 2, or null")
        try:
            count = int(checkmarks)
        except (TypeError, ValueError) as exc:
            raise ValueError("checkmarks must be 1, 2, or null") from exc
        if count not in {1, 2}:
            raise ValueError("checkmarks must be 1, 2, or null")
    if count is None:
        count = signal_count
    elif signal_count is not None and count != signal_count:
        raise ValueError(
            "Telegram checkmark count conflicts with delivery_ui_signal"
        )

    if count == 1:
        capture_state = "sent_unseen_at_capture"
        ui_signal = "✓"
        seen_at_capture = False
    elif count == 2:
        capture_state = "seen_at_or_before_capture"
        ui_signal = "✓✓"
        seen_at_capture = True
    else:
        capture_state = "unresolved_at_capture"
        ui_signal = None
        seen_at_capture = None

    eventual_seen = bool(
        seen_at_capture is True
        or exact_seen_at
        or read_receipt_seen
        or reply_at
    )
    if exact_seen_at:
        eventual_seen_basis = "exact_seen_at"
        seen_precision = "exact"
    elif read_receipt_seen:
        eventual_seen_basis = "message_read_receipt"
        seen_precision = "viewer_specific"
    elif reply_at:
        eventual_seen_basis = "reply_proves_prior_exposure"
        seen_precision = "bounded_by_reply"
    elif seen_at_capture is True:
        eventual_seen_basis = "two_checkmarks_at_capture"
        seen_precision = "at_or_before_capture"
    else:
        eventual_seen_basis = None
        seen_precision = "unknown"

    if eventual_seen:
        state = "seen"
    elif count == 1:
        state = "sent_unseen"
    else:
        state = "unknown"

    return {
        "schema": TELEGRAM_DELIVERY_SCHEMA,
        "platform": "telegram",
        "state": state,
        "capture_state": capture_state,
        "checkmark_count": count,
        "ui_signal": (
            signal
            or ("✓" if count == 1 else "✓✓" if count == 2 else None)
        ),
        "sent": count is not None or eventual_seen,
        "seen": eventual_seen,
        "seen_at_capture": seen_at_capture,
        "capture_read_state_known": (
            seen_at_capture is not None
        ),
        "seen_at": exact_seen_at,
        "seen_precision": seen_precision,
        "eventual_seen_established": eventual_seen,
        "eventual_seen_basis": eventual_seen_basis,
        # CAP-288: delivery state alone never authorizes a nonresponse
        # inference. The legacy keys previously had inverted semantics.
        "no_response_inference_allowed": False,
        "no_response_inference_allowed_at_capture": False,
        "unseen_at_capture": seen_at_capture is False,
        "capture_exposure_unresolved": seen_at_capture is None,
        "unseen_elapsed_is_response_latency": False,
        "delivery_establishes_nonresponse": False,
        "sent_or_delivered_proves_seen": False,
        "seen_proves_replied": False,
        "delivery_ui_moves_relational_state": False,
    }


def decode_presence(
    *,
    online: bool | None = None,
    exact_last_seen_at: str | None = None,
    coarse_last_seen: str | None = None,
    raw_status_text: str | None = None,
    observed_at: str | None = None,
    source_confidence: str | None = None,
) -> dict[str, Any]:
    exact = str(exact_last_seen_at or "").strip() or None
    observed = str(observed_at or "").strip() or None
    coarse = str(coarse_last_seen or "").strip() or None
    raw = str(raw_status_text or "").strip() or None
    confidence = str(source_confidence or "").strip() or None
    if exact and _dt(exact) is None:
        raise ValueError("exact last-seen time must be an ISO timestamp")
    if observed and _dt(observed) is None:
        raise ValueError("presence observed_at must be an ISO timestamp")

    if online is True:
        state = "online_now"
        precision = "screenshot_time"
    elif exact:
        state = "last_seen_exact"
        precision = "exact"
    elif coarse:
        state = "last_seen_coarse"
        precision = "coarse"
    else:
        state = "presence_unknown"
        precision = "unknown"
    return {
        "schema": TELEGRAM_PRESENCE_SCHEMA,
        "platform": "telegram",
        "state": state,
        "precision": precision,
        "online": online is True,
        "last_seen_at": exact,
        "coarse_last_seen": coarse,
        "raw_status_text": raw,
        "observed_at": observed,
        "source_confidence": confidence,
        "message_specific": False,
        "presence_context_only": True,
        "proves_specific_message_seen": False,
        "creates_message_seen_at": False,
        "proves_reply": False,
        "proves_intent": False,
        "proves_consent": False,
        "presence_moves_relational_state": False,
    }


def require_separate_story_availability(observation: dict[str, Any]) -> None:
    """Require separate source rows for availability and message/view claims."""
    if not story_availability_provenance(provenance=observation):
        return
    claim_keys = (
        "checkmarks", "delivery_ui_signal", "seen_at", "seen_by", "seen_receipts",
        "reply_at", "reply_to", "formal_reply_target", "formal_reply", "response_mode",
        "explicit_reply_metadata", "response_occurred", "raw_text", "text",
        "story_viewed", "viewed_at", "viewed_by", "story_view_receipt",
        "story_reacted", "reaction", "reactions", "initiator", "sustain",
        "reinitiation", "escalation", "directedness", "reciprocity_level",
        "semantic_valence", "content_intensity", "dyadic_intensity", "gate_effect",
    )
    for key in claim_keys:
        value = observation.get(key)
        # False is still a claim for explicit response/view/action states.
        if value is not None and value != "" and value != [] and value != {}:
            if key in ("formal_reply", "explicit_reply_metadata") and value is False:
                continue
            raise ValueError(STORY_AVAILABILITY_ERROR + ": separate availability from " + key)


def decode_story_availability(observation: dict[str, Any]) -> dict[str, Any]:
    """CAP-262: capture-scoped availability from explicit Telegram UI metadata.

    Input is a structured source observation, not a pixel classifier or a
    verified evidence receipt. Missing signals do not establish absence.
    This context-only decoder does not create a viewing or reaction record.
    """
    if not isinstance(observation, dict):
        raise ValueError("Story availability observation must be an object")
    allowed = {"ui_signal", "account_ref", "observer_account_ref", "post_count",
               "specific_story_ref", "observed_at", "source_ref", "era",
               "audience_label"}
    if set(observation) - allowed:
        raise ValueError("unsupported Story availability fields")

    def optional_text(key):
        value = observation.get(key)
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip() or len(value) > 300:
            raise ValueError("invalid Story availability " + key)
        return value.strip()

    signal = optional_text("ui_signal")
    if signal not in (None, "green_avatar_ring", "expanded_story_strip_account",
                      "account_story_navigation"):
        raise ValueError("unrecognized Story availability signal")
    account = optional_text("account_ref")
    observer = optional_text("observer_account_ref")
    source = optional_text("source_ref")
    observed = optional_text("observed_at")
    era = optional_text("era") or "unknown"
    if era not in ("historical", "current", "unknown"):
        raise ValueError("invalid Story availability era")
    if observed is not None:
        clock = _dt(observed)
        if clock is None or clock.utcoffset() is None:
            raise ValueError("Story observed_at requires an offset timestamp")
    count = observation.get("post_count")
    if count is not None and (type(count) is not int or not 1 <= count <= 10000):
        raise ValueError("Story post_count must be a positive bounded integer")
    story = optional_text("specific_story_ref")
    audience = optional_text("audience_label")
    if signal is None and any(v is not None for v in (count, story, audience)):
        raise ValueError("Story details require an explicit availability signal")
    if signal is None:
        state = "UNKNOWN"
    elif not all((account, observer, source)):
        state = "UNBOUND_AVAILABILITY_SIGNAL"
    else:
        state = "AVAILABLE_AT_SOURCE_CAPTURE"
    bound = state == "AVAILABLE_AT_SOURCE_CAPTURE"
    # CAP-266: the count is the explicitly visible account-level total in
    # this capture, not a count of viewers, reactions, or posts opened.
    # A ring or expanded strip alone does not prove navigation occurred.
    navigation = None
    if signal == "account_story_navigation":
        navigation = {
            "schema": "MSC-TELEGRAM-STORY-ACCOUNT-NAVIGATION-1.0",
            "source_capability": "CAP-266",
            "state": "BOUND_ACCOUNT_NAVIGATION" if bound else "UNBOUND_NAVIGATION_SIGNAL",
            "account_ref": account if bound else None,
            "observer_account_ref": observer if bound else None,
            "source_ref": source if bound else None,
            "observed_at": observed if bound else None,
            "era": era,
            "post_count": count if bound else None,
            "specific_story_ref": story if bound else None,
            "post_count_basis": "explicit_account_navigation" if bound and count is not None else "unknown",
            "specific_story_basis": "explicit_source_reference" if bound and story else "unknown",
            "count_is_capture_scoped": True,
            "count_is_lifetime_total": False,
            "count_inferred_from_story_reference": False,
            "viewing_established": False,
            "reaction_established": False,
            "source_tier_promoted": False,
            "context_only": True,
            "live_runtime_eligible": False,
        }
    return {
        "schema": TELEGRAM_STORY_AVAILABILITY_SCHEMA,
        "platform": "telegram",
        "source_capability": "CAP-262",
        **({"account_navigation": navigation} if navigation is not None else {}),
        "state": state,
        "ui_signal": signal,
        "account_ref": account,
        "observer_account_ref": observer,
        "source_ref": source,
        "observed_at": observed,
        "era": era,
        "story_available": True if bound else None,
        "post_count": count if bound else None,
        "specific_story_ref": story if bound else None,
        "audience_label": audience if bound else None,
        "audience_inferred": False,
        "absence_established": False,
        "availability_is_account_and_capture_scoped": True,
        "source_authenticity_verified": False,
        "source_tier_promoted": False,
        "context_only": True,
        "story_viewed": None,
        "story_reacted": None,
        "creates_view_receipt": False,
        "creates_reaction_receipt": False,
        "moves_relational_state": False,
        "moves_wall_state": False,
        "moves_gate_state": False,
        "moves_calibration_state": False,
        "live_runtime_eligible": False,
    }


def decode_response_timing(
    *,
    sent_at: str | None,
    seen_at: str | None,
    reply_at: str | None,
) -> dict[str, Any]:
    """Calculate descriptive intervals only from comparable exact timestamps.

    CAP-286: unresolved clocks and contradictory chronology cannot produce a
    valid post-view interval. No person-specific prior or state inference.
    CAP-287: send-to-reply describes total elapsed time, not post-view
    delay. The legacy preferred_latency selector is for display only.
    """
    def aware(value):
        parsed = _dt(value)
        return parsed if parsed is not None and parsed.utcoffset() is not None else None

    sent, seen, reply = (aware(value) for value in (sent_at, seen_at, reply_at))
    conflict = bool(
        (sent is not None and seen is not None and seen < sent)
        or (sent is not None and reply is not None and reply < sent)
        or (seen is not None and reply is not None and reply < seen)
    )
    send_to_reply = None
    post_view = None
    if not conflict:
        if sent is not None and reply is not None:
            send_to_reply = (reply - sent).total_seconds()
        if seen is not None and reply is not None:
            post_view = (reply - seen).total_seconds()

    if conflict:
        classification = "chronology_conflict"
    elif reply is None:
        classification = ("no_reply_observed" if reply_at is None
                          else "reply_time_unresolved")
    elif seen is None:
        classification = "reply_observed_seen_time_unresolved"
    elif post_view <= 60:
        classification = "immediate_post_view"
    elif post_view <= 300:
        classification = "short_post_view_delay"
    else:
        classification = "deferred_post_view_response"

    return {
        "sent_at": sent_at,
        "seen_at": seen_at,
        "reply_at": reply_at,
        "send_to_reply_seconds": send_to_reply,
        "post_view_latency_seconds": post_view,
        "classification": classification,
        "preferred_latency": ("post_view" if post_view is not None
                              else "send_to_reply" if send_to_reply is not None
                              else None),
        "post_view_latency_status": ("chronology_conflict" if conflict
                                     else "exact_interval" if post_view is not None
                                     else "unresolved"),
        "send_to_reply_status": ("chronology_conflict" if conflict
                                 else "exact_interval" if send_to_reply is not None
                                 else "unresolved"),
        "send_to_reply_scope": "total_send_to_reply_elapsed",
        "post_view_latency_scope": "seen_to_reply_elapsed",
        "preferred_latency_scope": ("seen_to_reply_elapsed" if post_view is not None
                                    else "total_send_to_reply_elapsed"
                                    if send_to_reply is not None else None),
        "preferred_latency_display_only": True,
        "send_to_reply_substitutes_for_post_view": False,
        "unseen_elapsed_is_response_latency": False,
        "unresolved_view_excludes_post_view_interval": seen is None,
        "latency_establishes_relational_state": False,
        "intent_inferred": False,
        "consent_inferred": False,
        "relational_state_mutated": False,
    }


def describe_reply_observation(*, delivery: dict[str, Any],
                               timing: dict[str, Any],
                               reply_at: str | None) -> dict[str, Any]:
    """CAP-289: distinguish supplied observation coverage from private intent.

    Missing reply metadata is not proof of an unanswered message, even with
    a read receipt. No elapsed-time threshold or current clock is consulted.
    """
    if timing.get("classification") == "chronology_conflict":
        status = "chronology_conflict"
    elif reply_at is not None:
        parsed = _dt(reply_at)
        status = ("reply_timestamp_supplied" if parsed is not None
                  and parsed.utcoffset() is not None else "reply_time_unresolved")
    elif delivery.get("eventual_seen_established") is True:
        status = "seen_no_reply_timestamp_supplied"
    elif delivery.get("unseen_at_capture") is True:
        status = "unseen_at_capture_reply_unresolved"
    else:
        status = "exposure_and_reply_unresolved"
    return {
        "schema": "MSC-REPLY-OBSERVATION-COVERAGE-1.0",
        "status": status,
        "scope": "supplied_record_only",
        "intent": "unresolved",
        "cause": "unresolved",
        "absence_of_reply_established": False,
        "nonresponse_inference_allowed": False,
        "relational_state_mutation_allowed": False,
    }


def decode_availability_willingness(
    *,
    accepted_now: bool | None = None,
    explicit_unwilling: bool | None = None,
    deferred_language: bool | None = None,
    external_constraint_disclosed: bool | None = None,
    later_reinitiated: bool | None = None,
    modality_substituted: bool | None = None,
) -> dict[str, Any]:
    """Separate immediate availability from willingness.

    Inputs are structured semantic observations, not raw-text guesses.
    """
    if explicit_unwilling is True:
        klass = "no_unwilling"
        availability = "closed"
        willingness = "closed"
    elif accepted_now is True:
        klass = "yes_available"
        availability = "open"
        willingness = "open"
    elif deferred_language and (later_reinitiated or modality_substituted):
        klass = "deferred_yes_temporarily_blocked"
        availability = "closed"
        willingness = "open"
    elif deferred_language:
        klass = "deferred_unresolved"
        availability = "closed"
        willingness = "unknown"
    elif accepted_now is False:
        klass = "no_cause_unresolved"
        availability = "closed"
        willingness = "unknown"
    else:
        klass = "unknown"
        availability = "unknown"
        willingness = "unknown"

    return {
        "classification": klass,
        "availability": availability,
        "willingness": willingness,
        "external_constraint": "observed_disclosed" if external_constraint_disclosed else "not_established",
        "relational_contraction_inferred": False,
    }


def decode_domain_response(
    *,
    response_occurred: bool | None,
    semantic_valence: float | None,
    content_intensity: float | None,
    dyadic_intensity: float | None,
    directedness: float | None,
    reciprocity_level: int | None,
    target_class: str | None,
    gate_effect: str | None = None,
) -> dict[str, Any]:
    """Keep response, valence, explicitness, directedness and consent separate.

    CAP-281: intensity is not polarity. These are independent supplied axes;
    a missing value remains unknown, regardless of the other axis. Neither
    intensity nor valence establishes consent, selection or enactment.
    """
    if semantic_valence is not None and not -1 <= float(semantic_valence) <= 1:
        raise ValueError("semantic_valence must be -1..1")
    for name, value in (
        ("content_intensity", content_intensity),
        ("dyadic_intensity", dyadic_intensity),
        ("directedness", directedness),
    ):
        if value is not None and not 0 <= float(value) <= 1:
            raise ValueError(f"{name} must be 0..1")
    if reciprocity_level is not None and not 0 <= int(reciprocity_level) <= 5:
        raise ValueError("reciprocity_level must be 0..5")

    return {
        "response_occurred": response_occurred,
        "semantic_valence": semantic_valence,
        "content_intensity": content_intensity,
        "dyadic_intensity": dyadic_intensity,
        "directedness": directedness,
        "reciprocity_level": reciprocity_level,
        "target_class": target_class or "unknown",
        "gate_effect": gate_effect,
        "content_equals_dyadic": False,
        "consent_inferred": False,
        "partner_selection_inferred": False,
        "enactment_inferred": False,
    }


def decode_interaction_observation(
    observation: dict[str, Any],
) -> dict[str, Any]:
    """Decode one structured interaction/action observation.

    Topology-derived fields such as an explicit reply target can establish a
    response/directness minimum. Semantic valence, comfort, escalation, gate
    effects, intensity, consent and selection are never inferred from message
    text by this deterministic decoder.
    """
    if not isinstance(observation, dict):
        raise ValueError("observation must be an object")
    require_separate_story_availability(observation)
    require_offline_ui_telemetry(provenance=observation)
    require_cross_chat_reply_separation(observation)
    packet = decode_packet(
        {
            "checkmarks": observation.get("checkmarks"),
            "delivery_ui_signal": observation.get(
                "delivery_ui_signal"
            ),
            "seen_at": observation.get("seen_at"),
            "seen_by": observation.get("seen_by"),
            "seen_receipts": observation.get("seen_receipts"),
            "seen_timezone": observation.get("seen_timezone"),
            "raw_seen_label": observation.get("raw_seen_label"),
            "seen_source_confidence": observation.get(
                "seen_source_confidence"
            ),
            "reply_at": observation.get("reply_at"),
            "sent_at": observation.get("event_time"),
            "channel": observation.get("channel"),
            "channel_type": (
                observation.get("channel_type")
                or observation.get("channel_class")
            ),
            "participant_count": observation.get("participant_count"),
            "private_group": observation.get("private_group"),
            "big_group": observation.get("big_group"),
            "presence_only": observation.get("presence_only"),
            "channel_source_confidence": observation.get(
                "channel_source_confidence"
            ),
            "group_activity_observed": observation.get(
                "group_activity_observed"
            ),
            "exposure_source_confidence": observation.get(
                "exposure_source_confidence"
            ),
            "online": observation.get("online"),
            "exact_last_seen_at": observation.get(
                "exact_last_seen_at"
            ),
            "coarse_last_seen": observation.get("coarse_last_seen"),
            "raw_status_text": observation.get("raw_status_text"),
            "presence_observed_at": observation.get(
                "presence_observed_at"
            ),
            "presence_source_confidence": observation.get(
                "presence_source_confidence"
            ),
            "formal_reply": bool(
                observation.get("formal_reply") is True
                or observation.get("response_mode") == "formal_reply"
            ),
            "formal_reply_target": observation.get("reply_to"),
            "target_label": observation.get("target_label"),
            "reply_target_time_label": observation.get(
                "reply_target_time_label"
            ),
            "reply_target_message_key": observation.get(
                "reply_target_message_key"
            ),
            "reply_target_event_time": observation.get(
                "reply_target_event_time"
            ),
            "raw_reply_descriptor": observation.get(
                "raw_reply_descriptor"
            ) or observation.get("reply_descriptor"),
            "reply_target_source_confidence": observation.get(
                "reply_target_source_confidence"
            ),
            "current_message_key": observation.get(
                "observation_key"
            ) or observation.get("message_key"),
            "adjacent_prior_message_keys": observation.get(
                "adjacent_prior_message_keys"
            ),
            "adjacency_source_confidence": observation.get(
                "adjacency_source_confidence"
            ),
            "explicit_reply_metadata": observation.get(
                "explicit_reply_metadata"
            ),
            "source_tier": observation.get("source_tier") or "tier3",
            "story_availability": observation.get("story_availability"),
        }
    )
    response = decode_domain_response(
        response_occurred=observation.get("response_occurred"),
        semantic_valence=observation.get("semantic_valence"),
        content_intensity=observation.get("content_intensity"),
        dyadic_intensity=observation.get("dyadic_intensity"),
        directedness=observation.get("directedness"),
        reciprocity_level=observation.get("reciprocity_level"),
        target_class=observation.get("target_class"),
        gate_effect=observation.get("gate_effect"),
    )
    return {
        "schema": SCHEMA,
        "delivery": packet["delivery"],
        "read_receipts": packet["read_receipts"],
        "presence": packet["presence"],
        **({"story_availability": packet["story_availability"]}
           if "story_availability" in packet else {}),
        "timing": packet["timing"],
        "reply_observation_coverage": packet["reply_observation_coverage"],
        "channel": packet.get("channel"),
        "channel_classification": packet.get(
            "channel_classification"
        ),
        "exposure": packet.get("exposure"),
        "formal_reply_target": observation.get("reply_to"),
        "cross_chat_inference_is_formal_reply": False,
        "reply_target": packet.get("reply_target"),
        "adjacency": packet.get("adjacency"),
        "response": response,
        "initiator": observation.get("initiator"),
        "sustain": observation.get("sustain"),
        "reinitiation": observation.get("reinitiation"),
        "escalation": observation.get("escalation"),
        "response_mode": observation.get("response_mode"),
        "comfort_state": observation.get("comfort_state"),
        "constraint_state": observation.get("constraint_state"),
        "trigger_dependency": observation.get("trigger_dependency"),
        "directedness_basis": observation.get("directedness_basis"),
        "reciprocity_basis": observation.get("reciprocity_basis"),
        "initiator_basis": observation.get("initiator_basis"),
        "sustain_basis": observation.get("sustain_basis"),
        "semantic_text_interpretation_performed": False,
        "consent_inferred": False,
        "partner_selection_inferred": False,
        "enactment_inferred": False,
        "wall_state_mutated": False,
    }


def classify_spike(
    *,
    pre_baseline: float,
    peak: float,
    post_baseline: float,
    trigger_count: int = 1,
    trigger_dependency: float = 0.0,
    reinitiated_without_original_trigger: bool = False,
) -> dict[str, Any]:
    """Classify excursion vs structural displacement without treating peak as state."""
    pre = float(pre_baseline)
    peak = float(peak)
    post = float(post_baseline)
    dependency = max(0.0, min(1.0, float(trigger_dependency)))
    amplitude = peak - pre
    displacement = post - pre
    if amplitude <= 0:
        kind = "no_positive_excursion"
    elif (
        trigger_count > 1
        and dependency >= 0.6
        and not reinitiated_without_original_trigger
    ):
        kind = "context_fed_spike_train"
    elif abs(displacement) <= max(0.5, abs(amplitude) * 0.1):
        kind = "contextual_excursion"
    elif displacement > 0 and reinitiated_without_original_trigger:
        kind = "structural_ratchet_candidate"
    elif displacement > 0:
        kind = "partial_retention"
    else:
        kind = "contraction_or_negative_displacement"

    effective_sustain = max(0.0, 1.0 - dependency)
    return {
        "classification": kind,
        "pre_baseline": pre,
        "peak": peak,
        "post_baseline": post,
        "amplitude": amplitude,
        "baseline_displacement": displacement,
        "trigger_count": int(trigger_count),
        "trigger_dependency": dependency,
        "effective_sustain_factor": effective_sustain,
        "peak_equals_structural_state": False,
    }


def merge_channel_events(events: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge channel branches chronologically while preserving unresolved ordering."""
    rows = [dict(item) for item in events if isinstance(item, dict)]

    def key(item: dict[str, Any]) -> tuple:
        parsed = _dt(item.get("event_time"))
        return (
            parsed or datetime.datetime.max.replace(tzinfo=datetime.timezone.utc),
            str(item.get("concurrent_group") or ""),
            str(item.get("channel") or ""),
            str(item.get("event_id") or ""),
        )

    rows.sort(key=key)
    for item in rows:
        require_no_personal_d_durable_enacted_partnership_stage(provenance=item)
        require_no_personal_c4_unofficial_bilateral_partner_role_frontier(provenance=item)
        require_no_personal_c3_durable_behavioral_selection(provenance=item)
        require_no_personal_c2_emerging_behavioral_selection(provenance=item)
        require_no_personal_c1_partner_viability(provenance=item)
        require_no_personal_c_to_d_stage(provenance=item)
        require_no_personal_expressive_high_r_initiation(provenance=item)
        require_no_personal_high_r_reciprocity(provenance=item)
        require_no_personal_rc_escalation(provenance=item)
        require_no_personal_rc_initiation(provenance=item)
        require_no_personal_r9_choice_topic(provenance=item)
        require_no_personal_r8_adjacency(provenance=item)
        require_no_personal_receive_frontier(provenance=item)
        require_no_personal_recalibration(provenance=item)
        require_no_constraint_return_authority(provenance=item)
        require_no_state_return_authority(provenance=item)
        require_no_construction_depth_frontier(provenance=item)
        require_no_floor_depth_frontier(provenance=item)
        require_no_enacted_depth_frontier(provenance=item)
        require_no_selected_depth_frontier(provenance=item)
        require_no_selectable_depth_frontier(provenance=item)
        require_no_flow_depth_frontier(provenance=item)
        require_no_observable_depth_frontier(provenance=item)
        require_no_attention_allocation_prior(provenance=item)
        require_no_halo_icon_only_authority(provenance=item)
        require_no_multichat_sustain_weighting(provenance=item)
        require_no_attention_switch_candidate(provenance=item)
        require_cross_chat_reply_separation(item)
        item.setdefault("cross_chat_link", "unresolved")
        item.setdefault("formal_reply_target", None)
        reply_target = decode_reply_target(
            formal_reply=bool(item.get("formal_reply_target")),
            target_descriptor=item.get("formal_reply_target"),
            target_label=item.get("target_label"),
            target_time_label=item.get("reply_target_time_label"),
            target_message_key=item.get("reply_target_message_key"),
            target_event_time=item.get("reply_target_event_time"),
            raw_reply_descriptor=item.get("raw_reply_descriptor"),
            source_confidence=item.get("reply_target_source_confidence"),
            explicit_reply_metadata=bool(item.get("formal_reply_target")),
        )
        item["reply_target"] = reply_target
        item["formal_reply_is_direct_evidence"] = reply_target[
            "formal_reply_is_direct_evidence"
        ]
        item["cross_chat_inference_is_formal_reply"] = False
    return rows


def decode_packet(packet: dict[str, Any]) -> dict[str, Any]:
    """Produce a deterministic decoder record from structured source metadata."""
    if not isinstance(packet, dict):
        raise ValueError("packet must be an object")
    require_separate_story_availability(packet)
    require_offline_ui_telemetry(provenance=packet)
    require_cross_chat_reply_separation(packet)
    channel_classification = decode_channel_classification(
        packet.get("channel"),
        channel_type=(
            packet.get("channel_type")
            or packet.get("channel_class")
        ),
        participant_count=packet.get("participant_count"),
        private_group=packet.get("private_group"),
        big_group=packet.get("big_group"),
        presence_only=packet.get("presence_only"),
        source_confidence=packet.get("channel_source_confidence"),
    )
    reply_target = decode_reply_target(
        formal_reply=(
            packet.get("formal_reply") is True
            or bool(packet.get("formal_reply_target"))
        ),
        target_descriptor=(
            packet.get("formal_reply_target")
            or packet.get("reply_to")
        ),
        target_label=packet.get("target_label"),
        target_time_label=packet.get("reply_target_time_label"),
        target_message_key=packet.get("reply_target_message_key"),
        target_event_time=packet.get("reply_target_event_time"),
        raw_reply_descriptor=packet.get("raw_reply_descriptor"),
        source_confidence=packet.get("reply_target_source_confidence"),
        explicit_reply_metadata=(
            packet.get("explicit_reply_metadata")
            if packet.get("explicit_reply_metadata") is not None
            else bool(packet.get("formal_reply_target"))
        ),
    )
    adjacency = decode_ambiguous_adjacency(
        current_message_key=packet.get("current_message_key"),
        adjacent_prior_message_keys=packet.get(
            "adjacent_prior_message_keys"
        ),
        source_confidence=packet.get(
            "adjacency_source_confidence"
        ),
    )
    read_receipts = decode_seen_receipts(
        sent_at=packet.get("sent_at"),
        reply_at=packet.get("reply_at"),
        seen_at=packet.get("seen_at"),
        seen_by=packet.get("seen_by"),
        seen_receipts=packet.get("seen_receipts"),
        seen_timezone=packet.get("seen_timezone"),
        raw_seen_label=packet.get("raw_seen_label"),
        source_confidence=packet.get("seen_source_confidence"),
    )
    exposure = decode_exposure_context(
        channel_classification,
        target_label=packet.get("target_label"),
        seen_by=read_receipts.get("seen_by"),
        group_activity_observed=packet.get(
            "group_activity_observed"
        ),
        source_confidence=(
            packet.get("exposure_source_confidence")
            or packet.get("seen_source_confidence")
            or packet.get("channel_source_confidence")
        ),
    )
    delivery = decode_delivery_state(
        checkmarks=packet.get("checkmarks"),
        ui_signal=packet.get("delivery_ui_signal"),
        exact_seen_at=read_receipts.get("earliest_seen_at"),
        read_receipt_seen=bool(
            read_receipts.get("exact_message_seen")
        ),
        reply_at=packet.get("reply_at"),
    )
    presence = decode_presence(
        online=packet.get("online"),
        exact_last_seen_at=packet.get("exact_last_seen_at"),
        coarse_last_seen=packet.get("coarse_last_seen"),
        raw_status_text=packet.get("raw_status_text"),
        observed_at=packet.get("presence_observed_at"),
        source_confidence=packet.get("presence_source_confidence"),
    )
    # The earliest receipt of several viewers is not a uniquely linked view.
    # Preserve receipts separately; do not manufacture a response interval.
    timing = decode_response_timing(
        sent_at=packet.get("sent_at"),
        seen_at=(read_receipts.get("earliest_seen_at")
                 if read_receipts.get("receipt_count") == 1
                 and read_receipts.get("earliest_seen_precision") == "exact"
                 else None),
        reply_at=packet.get("reply_at"),
    )
    return {
        "schema": SCHEMA,
        "delivery": delivery,
        "read_receipts": read_receipts,
        "presence": presence,
        **({"story_availability": decode_story_availability(packet["story_availability"])}
           if packet.get("story_availability") is not None else {}),
        "timing": timing,
        "reply_observation_coverage": describe_reply_observation(
            delivery=delivery, timing=timing, reply_at=packet.get("reply_at")),
        "channel": packet.get("channel"),
        "channel_classification": channel_classification,
        "exposure": exposure,
        "formal_reply_target": packet.get("formal_reply_target"),
        "cross_chat_inference_is_formal_reply": False,
        "reply_target": reply_target,
        "adjacency": adjacency,
        "source_tier": packet.get("source_tier") or "tier3",
        "ui_metadata_moves_relational_state": False,
        "presence_proves_view": False,
        "missing_response_proves_disengagement": False,
    }
