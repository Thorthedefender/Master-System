"""Learning Thor reviewed interactions -> native MSC action-sensor state."""
from __future__ import annotations

import hashlib
from typing import Any

from services.ingest.msc_source_tier import (
    assign_source_tier, authoritative_source_tier, govern_contextual_telemetry,
    story_availability_provenance, require_offline_ui_telemetry,
    require_nonrelational_chat_ui,
)
from services.ingest.msc_dashboard_evidence_guard import dashboard_provenance
from services.relational.msc_interaction_decoder import (
    decode_channel_classification,
    decode_interaction_observation,
    decode_story_availability,
    require_separate_story_availability,
    decode_text_correction_sequence,
)


SCHEMA = "MSC-LEARNING-THOR-INTERACTION-MATERIALIZATION-1.0"
CANDIDATE_SCHEMA = "MSC-LT-INTERACTION-CANDIDATE-1.0"
REPLAY_SCHEMA = "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"


def _resolve_person(
    label: Any,
    bindings: dict[str, Any],
) -> str | None:
    clean = str(label or "").strip().casefold()
    if not clean:
        return None
    for source_label, person_id in bindings.items():
        if str(source_label or "").strip().casefold() == clean:
            value = str(person_id or "").strip()
            return value or None
    return None


def _other_bound_person(
    speaker_id: str | None,
    *,
    actor_id: str | None,
    counterpart_id: str | None,
) -> str | None:
    if not speaker_id:
        return None
    if speaker_id == actor_id:
        return counterpart_id
    if speaker_id == counterpart_id:
        return actor_id
    return None



_SCREENSHOT_CLASSES = {
    "RAW_SCREENSHOT",
    "RAW_SCREENSHOT_CURRENT_RECOVERED",
    "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
}


def interaction_candidate_from_raw_screenshot(
    package: dict[str, Any],
) -> dict[str, Any] | None:
    if not isinstance(package, dict) or dashboard_provenance(provenance=package):
        return None
    artifact_class = str(
        package.get("artifact_class") or ""
    ).strip().upper()
    if artifact_class not in _SCREENSHOT_CLASSES:
        return None
    sections = (
        package.get("canonical_interaction_decode")
        if isinstance(
            package.get("canonical_interaction_decode"),
            list,
        )
        else []
    )
    if not sections:
        return None

    raw_source = bool(package.get("raw_source"))
    source_tier_assignment = (
        package.get("source_tier_assignment")
        if isinstance(package.get("source_tier_assignment"), dict)
        else {}
    )
    if authoritative_source_tier(source_tier_assignment) is None:
        source_tier_assignment = assign_source_tier(
            declared_source_tier=package.get("source_tier"),
            artifact_class=artifact_class,
            raw_source=raw_source,
            trusted_manifest=bool(
                package.get("trusted_package_manifest", True)
            ),
            source_kind="raw_screenshot_canonical_decode",
            content_origin="package_canonical_reference_text",
        )
    normalized_source_tier = authoritative_source_tier(
        source_tier_assignment
    )
    evidence_credit = str(
        package.get("evidence_credit") or ""
    ).strip().lower()
    runtime_eligible = bool(
        artifact_class == "RAW_SCREENSHOT"
        and raw_source
        and normalized_source_tier == "tier1"
        and evidence_credit not in {"zero_additional_credit", "none"}
    )
    observations: list[dict[str, Any]] = []
    episodes: list[dict[str, Any]] = []
    for section in sections[:2]:
        if not isinstance(section, dict):
            continue
        group_id = str(section.get("group_id") or "").strip()
        section_sha = str(
            section.get("section_sha256") or ""
        ).strip().lower()
        reference_path = str(
            section.get("reference_path") or ""
        ).strip()
        if not group_id or len(section_sha) != 64 or not reference_path:
            continue
        group_ref = "lt-raw-screenshot-group:" + group_id
        channel = str(section.get("channel") or "").strip() or None
        channel_type = str(
            section.get("channel_type") or channel or ""
        ).strip() or None
        channel_source_confidence = str(
            section.get("channel_source_confidence") or ""
        ).strip() or None
        linked_names = list(
            section.get("linked_screenshot_names") or []
        )[:100]
        archive_links = [
            dict(item)
            for item in (
                section.get("linked_screenshot_archive_refs")
                if isinstance(
                    section.get("linked_screenshot_archive_refs"),
                    list,
                )
                else []
            )[:100]
            if isinstance(item, dict)
        ]
        messages = (
            section.get("messages")
            if isinstance(section.get("messages"), list)
            else []
        )
        episode_start = len(observations)
        for message in messages[:80]:
            if not isinstance(message, dict):
                continue
            raw_text = (
                message.get("text")
                if isinstance(message.get("text"), str)
                else None
            )
            raw_text_sha256 = (
                hashlib.sha256(
                    raw_text.encode("utf-8")
                ).hexdigest()
                if raw_text is not None
                else None
            )
            speaker = str(
                message.get("speaker_label") or ""
            ).strip()
            event_time = str(
                message.get("event_time") or ""
            ).strip()
            message_key = str(
                message.get("message_key") or ""
            ).strip()
            if not speaker or not event_time or not message_key:
                continue
            target = str(
                message.get("target_label") or ""
            ).strip() or None
            reply_metadata = (
                message.get("reply_target_metadata")
                if isinstance(message.get("reply_target_metadata"), dict)
                else {}
            )
            explicit_reply_metadata = bool(
                reply_metadata.get("explicit_reply_metadata")
                or (
                    message.get("formal_reply")
                    and message.get("reply_descriptor")
                    and target
                )
            )
            formal_reply = bool(
                message.get("formal_reply")
                and target
                and explicit_reply_metadata
            )
            observations.append(
                {
                    "observation_key": message_key[:500],
                    "event_time": event_time,
                    "source_time_precision": message.get(
                        "source_time_precision"
                    ),
                    "source_timezone": message.get("source_timezone"),
                    "channel": channel,
                    "channel_type": channel_type,
                    "channel_source_confidence": (
                        channel_source_confidence
                    ),
                    "speaker_label": speaker,
                    "target_label": target,
                    "reply_to": (
                        reply_metadata.get("raw_reply_descriptor")
                        or message.get("reply_descriptor")
                        if formal_reply
                        else None
                    ),
                    "raw_reply_descriptor": (
                        reply_metadata.get("raw_reply_descriptor")
                        or message.get("reply_descriptor")
                        if formal_reply
                        else None
                    ),
                    "explicit_reply_metadata": explicit_reply_metadata,
                    "reply_target_time_label": reply_metadata.get(
                        "target_time_label"
                    ),
                    "reply_target_message_key": reply_metadata.get(
                        "target_message_key"
                    ),
                    "reply_target_event_time": reply_metadata.get(
                        "target_event_time"
                    ),
                    "reply_target_source_confidence": (
                        reply_metadata.get("source_confidence")
                    ),
                    "modality": message.get("modality") or "text",
                    "checkmarks": message.get("checkmarks"),
                    "delivery_ui_signal": message.get(
                        "delivery_ui_signal"
                    ),
                    "seen_at": message.get("seen_at"),
                    "seen_by": message.get("seen_by"),
                    "seen_receipts": message.get("seen_receipts"),
                    "seen_timezone": message.get("seen_timezone"),
                    "raw_seen_label": message.get("raw_seen_label"),
                    "seen_source_confidence": (
                        message.get("seen_source_confidence")
                        or message.get("source_confidence")
                    ),
                    "reply_at": message.get("reply_at"),
                    "delivery_source_confidence": message.get(
                        "source_confidence"
                    ),
                    "text": raw_text,
                    "raw_text": raw_text,
                    "raw_text_sha256": raw_text_sha256,
                    "raw_text_utf8_bytes": (
                        len(raw_text.encode("utf-8"))
                        if raw_text is not None
                        else None
                    ),
                    "raw_text_characters": (
                        len(raw_text)
                        if raw_text is not None
                        else None
                    ),
                    "raw_text_schema": (
                        "MSC-EVIDENCE-RAW-TEXT-1.0"
                        if raw_text is not None
                        else None
                    ),
                    "normalization_performed": False,
                    "response_occurred": (
                        True if formal_reply else None
                    ),
                    "response_mode": (
                        "formal_reply" if formal_reply else None
                    ),
                    "directedness": (
                        1.0 if formal_reply else None
                    ),
                    "directedness_basis": (
                        "canonical_formal_reply_target"
                        if formal_reply
                        else "unresolved"
                    ),
                    "reciprocity_level": (
                        1 if formal_reply else None
                    ),
                    "reciprocity_basis": (
                        "canonical_formal_reply_minimum_observed"
                        if formal_reply
                        else None
                    ),
                    "initiator": None,
                    "sustain": None,
                    "reinitiation": None,
                    "escalation": None,
                    "source_ref": group_ref,
                    "source_revision_id": section_sha,
                    "canonical_reference_path": reference_path,
                    "canonical_group_id": group_id,
                    "linked_screenshot_names": linked_names,
                    "linked_screenshot_archive_refs": archive_links,
                    "content_origin": (
                        "package_canonical_reference_text"
                    ),
                }
            )

        section_observations = observations[episode_start:]
        if section_observations:
            episode_id = "lt-episode:" + group_id
            longitudinal_anchor_id = (
                "lt-longitudinal-anchor:" + group_id
            )
            member_count = len(section_observations)
            event_times = sorted(
                str(item.get("event_time") or "")
                for item in section_observations
                if str(item.get("event_time") or "")
            )
            for member_index, item in enumerate(
                section_observations,
                start=1,
            ):
                item.update(
                    {
                        "episode_id": episode_id,
                        "episode_member_index": member_index,
                        "episode_member_count": member_count,
                        "longitudinal_anchor_id": longitudinal_anchor_id,
                        "longitudinal_replication_unit": "episode",
                        "episode_longitudinal_anchor_credit": 1.0,
                        "turn_incremental_longitudinal_credit": 0.0,
                    }
                )
            episodes.append(
                {
                    "schema": "MSC-EVIDENCE-EPISODE-1.0",
                    "episode_id": episode_id,
                    "canonical_group_id": group_id,
                    "source_ref": group_ref,
                    "source_revision_id": section_sha,
                    "canonical_reference_path": reference_path,
                    "channel": channel,
                    "linked_screenshot_names": linked_names,
                    "linked_screenshot_archive_refs": archive_links,
                    "member_count": member_count,
                    "event_time_start": (
                        event_times[0] if event_times else None
                    ),
                    "event_time_end": (
                        event_times[-1] if event_times else None
                    ),
                    "longitudinal_anchor_id": longitudinal_anchor_id,
                    "longitudinal_anchor_credit": 1.0,
                    "turn_incremental_longitudinal_credit": 0.0,
                    "grouping_basis": "canonical_decode_group",
                    "cross_day_replication_required_for_new_anchor": True,
                }
            )
    if not observations:
        return None
    return {
        "schema": CANDIDATE_SCHEMA,
        "status": "candidate_ready",
        "source_kind": "raw_screenshot_canonical_decode",
        "observation_count": len(observations),
        "episode_count": len(episodes),
        "longitudinal_anchor_count": len(episodes),
        "unresolved_time_count": 0,
        "episodes": episodes,
        "observations": observations,
        "source_policy": {
            "raw_source": raw_source,
            "raw_asset_anchor": True,
            "derived_runtime_copy": False,
            "runtime_eligible": runtime_eligible,
            "event_origin": "migrated_legacy_source",
            "source_tier": normalized_source_tier,
            "source_tier_assignment": source_tier_assignment,
            "artifact_class": artifact_class,
            "evidence_credit": package.get("evidence_credit"),
            "content_origin": "package_canonical_reference_text",
            "ocr_performed": False,
            "longitudinal_replication_unit": "episode",
            "turns_in_same_episode_are_independent_anchors": False,
        },
        "authoritative": False,
        "owner_review_required": True,
        "decoder_required": True,
        "counterpart_relational_evidence": runtime_eligible,
        "wall_state_mutated": False,
        "calibration_state_mutated": False,
        "gate_state_mutated": False,
        "missing_fields_invented": False,
    }


def materialize_learning_thor_interaction_candidate(
    candidate: dict[str, Any],
    *,
    migration_store: Any,
    relational_store: Any,
    actor: str,
) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be an object")
    payload = (
        candidate.get("payload")
        if isinstance(candidate.get("payload"), dict)
        else {}
    )
    interaction = (
        payload.get("interaction_candidate")
        if isinstance(payload.get("interaction_candidate"), dict)
        else {}
    )
    if (
        payload.get("schema") != REPLAY_SCHEMA
        or interaction.get("schema") != CANDIDATE_SCHEMA
    ):
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if dashboard_provenance(provenance=candidate):
        return {"ok": False, "schema": SCHEMA, "status": "rejected_dashboard_evidence",
                "materialized": False, "reason": "CAP-249 dashboard presentation only"}
    if str(candidate.get("status") or "").strip().lower() != "approved":
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_owner_approval",
            "materialized": False,
        }
    if interaction.get("status") != "candidate_ready":
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_incomplete_interaction",
            "materialized": False,
            "reason": "interaction candidate is incomplete",
        }

    job_id = str(candidate.get("job_id") or "").strip()
    binding = migration_store.learning_thor_project_binding_for_job(job_id) or {}
    relation_id = str(binding.get("relation_id") or "").strip()
    if not relation_id:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_project_binding",
            "materialized": False,
        }
    actor_id = str(binding.get("actor_person_id") or "").strip() or None
    counterpart_id = (
        str(binding.get("counterpart_person_id") or "").strip() or None
    )
    label_bindings = (
        binding.get("source_label_bindings")
        if isinstance(binding.get("source_label_bindings"), dict)
        else {}
    )

    artifact_id = str(candidate.get("artifact_id") or "").strip()
    sha256 = str(candidate.get("artifact_sha256") or "").strip().lower()
    relative_path = str(candidate.get("relative_path") or artifact_id).strip()
    if not artifact_id or len(sha256) != 64 or not relative_path:
        raise ValueError("interaction candidate lacks artifact identity")

    policy = (
        interaction.get("source_policy")
        if isinstance(interaction.get("source_policy"), dict)
        else {}
    )
    require_nonrelational_chat_ui(interaction.get("source_kind"), payload.get("replay_role"),
                                 provenance=payload)
    require_nonrelational_chat_ui(provenance=interaction)
    runtime_eligible = bool(policy.get("runtime_eligible"))
    raw_source = bool(policy.get("raw_source"))
    event_origin = str(
        policy.get("event_origin")
        or (
            "migrated_legacy_source"
            if raw_source
            else "migrated_legacy_derivation"
        )
    ).strip()
    source_tier_assignment = (
        policy.get("source_tier_assignment")
        or payload.get("source_tier_assignment")
    )
    if authoritative_source_tier(source_tier_assignment) is None:
        source_tier_assignment = assign_source_tier(
            declared_source_tier=(
                policy.get("source_tier")
                or payload.get("source_tier")
            ),
            artifact_class=payload.get("artifact_class"),
            raw_source=raw_source,
            trusted_manifest=True,
            source_kind=(
                interaction.get("source_kind")
                or payload.get("replay_role")
            ),
            content_origin=policy.get("content_origin"),
        )
    source_tier = authoritative_source_tier(
        source_tier_assignment
    )
    if source_tier is None:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_source_tier",
            "materialized": False,
            "relation_id": relation_id,
            "artifact_id": artifact_id,
            "declared_source_tier": payload.get("source_tier"),
            "reason": (
                "Evidence Engine source-tier assignment is unresolved; "
                "interaction materialization will not guess or promote a tier"
            ),
        }

    observations = (
        interaction.get("observations")
        if isinstance(interaction.get("observations"), list)
        else []
    )
    episode_definitions = (
        interaction.get("episodes")
        if isinstance(interaction.get("episodes"), list)
        else []
    )
    # Availability-only source rows never enter message adjacency, correction,
    # episode-credit or action creation. Validate mixed claims before writes.
    for definition in episode_definitions:
        require_nonrelational_chat_ui(provenance=definition)
    for source in observations[:500]:
        require_offline_ui_telemetry(provenance=source)
        if isinstance(source, dict) and story_availability_provenance(provenance=source):
            require_separate_story_availability(source)
            decode_story_availability(source.get("story_availability") or {})
    text_correction_candidates: list[dict[str, Any]] = []
    correction_membership: dict[str, list[dict[str, Any]]] = {}
    for current_index in range(1, len(observations)):
        prior = observations[current_index - 1]
        current = observations[current_index]
        if not isinstance(prior, dict) or not isinstance(current, dict):
            continue
        if any(story_availability_provenance(provenance=row) for row in (prior, current)):
            continue
        decoded_correction = decode_text_correction_sequence(
            prior,
            current,
        )
        if not decoded_correction.get("established"):
            continue
        prior_key = str(
            prior.get("observation_key")
            or prior.get("message_key")
            or ""
        ).strip()
        current_key = str(
            current.get("observation_key")
            or current.get("message_key")
            or ""
        ).strip()
        if not prior_key or not current_key:
            continue
        sequence_key = (
            "lt-text-correction:"
            + hashlib.sha256(
                (prior_key + "\0" + current_key).encode("utf-8")
            ).hexdigest()
        )
        descriptor = {
            **decoded_correction,
            "sequence_key": sequence_key,
            "prior_message_key": prior_key,
            "correction_message_key": current_key,
        }
        text_correction_candidates.append(descriptor)
        correction_membership.setdefault(prior_key, []).append(
            {
                "sequence_key": sequence_key,
                "role": "original_typo_turn",
            }
        )
        correction_membership.setdefault(current_key, []).append(
            {
                "sequence_key": sequence_key,
                "role": "correction_turn",
            }
        )
    adjacency_by_key: dict[str, dict[str, Any]] = {}
    for current_index in range(1, len(observations)):
        current = observations[current_index]
        if not isinstance(current, dict) or story_availability_provenance(provenance=current):
            continue
        if (
            current.get("explicit_reply_metadata")
            or current.get("formal_reply")
            or current.get("response_mode") == "formal_reply"
        ):
            continue
        current_key = str(
            current.get("observation_key")
            or current.get("message_key")
            or ""
        ).strip()
        current_speaker = str(
            current.get("speaker_label") or ""
        ).strip()
        current_channel = str(
            current.get("channel") or ""
        ).strip()
        if not current_key or not current_speaker:
            continue

        candidates: list[str] = []
        for prior_index in range(current_index - 1, -1, -1):
            prior = observations[prior_index]
            if not isinstance(prior, dict) or story_availability_provenance(provenance=prior):
                break
            prior_channel = str(
                prior.get("channel") or ""
            ).strip()
            if (
                current_channel
                and prior_channel
                and current_channel.casefold()
                != prior_channel.casefold()
            ):
                break
            prior_speaker = str(
                prior.get("speaker_label") or ""
            ).strip()
            if (
                prior_speaker
                and prior_speaker.casefold()
                == current_speaker.casefold()
            ):
                break
            prior_key = str(
                prior.get("observation_key")
                or prior.get("message_key")
                or ""
            ).strip()
            if prior_key:
                candidates.insert(0, prior_key)
            if len(candidates) >= 12:
                break
        if candidates:
            adjacency_by_key[current_key] = {
                "adjacent_prior_message_keys": candidates,
                "adjacency_source_confidence": (
                    "canonical_source_sequence_order"
                ),
            }

    episode_by_id = {
        str(item.get("episode_id") or "").strip(): item
        for item in episode_definitions
        if isinstance(item, dict)
        and str(item.get("episode_id") or "").strip()
    }
    events = []
    story_context_count = 0
    actions = []
    text_records = []
    text_correction_records = []
    episode_records = []
    event_by_observation_key: dict[str, dict[str, Any]] = {}
    materialized_episode_ids: set[str] = set()
    unresolved_labels = []
    reviewed_at = str(candidate.get("updated_at") or "").strip()

    for index, source in enumerate(observations[:500], start=1):
        if not isinstance(source, dict):
            continue
        key = str(
            source.get("observation_key") or f"interaction-{index}"
        ).strip()[:500]
        event_time = str(source.get("event_time") or "").strip()
        if story_availability_provenance(provenance=source):
            if not key or not event_time:
                continue
            availability = decode_story_availability(source.get("story_availability") or {})
            if availability.get("observed_at") is not None:
                event_time = availability["observed_at"]
            governance = govern_contextual_telemetry(
                telemetry_kind="story_availability", source_tier_assignment=source_tier_assignment)
            # Keep reviewed context separate even from prior incorrectly
            # classified interaction identities. No action, episode or text row.
            event = relational_store.record_event(
                relation_id=relation_id,
                source_kind="telegram_story_availability",
                source_ref=artifact_id,
                source_revision_id=sha256,
                evidence_unit_id=key,
                event_time=event_time,
                available_to_engine_at=reviewed_at or event_time,
                event_timezone=source.get("source_timezone"),
                source_tier=source_tier,
                modality="story_availability",
                summary="Reviewed Telegram Story availability context",
                event_origin=event_origin,
                runtime_eligible=False,
                coverage={"telegram_story_availability": availability,
                          "contextual_telemetry_governance": governance},
                source_cursor={"artifact_id": artifact_id, "job_id": job_id,
                               "relative_path": relative_path, "observation_key": key},
                metadata={"source_project": "Learning Thor",
                          "telegram_story_availability": availability,
                          "contextual_telemetry_governance": governance,
                          "owner_approved_source": True,
                          "live_runtime_exclusion_reason": "availability only; not view evidence"},
                actor=str(actor or "owner-admin"),
            )
            events.append(event)
            story_context_count += 1
            continue
        speaker_label = str(source.get("speaker_label") or "").strip()
        speaker_id = _resolve_person(speaker_label, label_bindings)
        if not key or not event_time or not speaker_id:
            if speaker_label:
                unresolved_labels.append(speaker_label)
            continue

        target_label = str(source.get("target_label") or "").strip()
        target_id = _resolve_person(target_label, label_bindings)
        channel = str(source.get("channel") or "").strip() or None
        channel_classification = decode_channel_classification(
            channel,
            channel_type=(
                source.get("channel_type")
                or source.get("channel_class")
            ),
            participant_count=source.get("participant_count"),
            private_group=source.get("private_group"),
            big_group=source.get("big_group"),
            presence_only=source.get("presence_only"),
            source_confidence=source.get(
                "channel_source_confidence"
            ),
        )
        contextual_telemetry_governance = govern_contextual_telemetry(
            telemetry_kind=(
                source.get("contextual_telemetry_kind")
                or source.get("telemetry_kind")
            ),
            modality=source.get("modality"),
            channel_classification=channel_classification,
            source_kind=source.get("source_kind"),
            content_origin=source.get("content_origin"),
            source_tier=source_tier,
        )
        contextual_governance = (
            contextual_telemetry_governance
            if contextual_telemetry_governance.get("status") == "governed"
            else None
        )
        if (
            target_id is None
            and channel_classification.get("classification")
            == "direct_dm"
        ):
            target_id = _other_bound_person(
                speaker_id,
                actor_id=actor_id,
                counterpart_id=counterpart_id,
            )

        exact_text = (
            source.get("raw_text")
            if isinstance(source.get("raw_text"), str)
            else (
                source.get("text")
                if isinstance(source.get("text"), str)
                else None
            )
        )
        exact_text_sha256 = (
            hashlib.sha256(
                exact_text.encode("utf-8")
            ).hexdigest()
            if exact_text is not None
            else None
        )
        declared_text_sha256 = str(
            source.get("raw_text_sha256") or ""
        ).strip().lower() or None
        if (
            declared_text_sha256 is not None
            and declared_text_sha256 != exact_text_sha256
        ):
            raise ValueError(
                "raw_text SHA-256 does not match exact message text"
            )

        adjacency_context = adjacency_by_key.get(key) or {}
        decoder_input = {
            **source,
            **adjacency_context,
            "source_tier": source_tier,
            "target_class": (
                source.get("target_class")
                or (
                    "bound_counterpart"
                    if target_id
                    else "group_or_unresolved"
                )
            ),
        }
        decoded = decode_interaction_observation(decoder_input)
        exposure = (
            dict(decoded.get("exposure"))
            if isinstance(decoded.get("exposure"), dict)
            else {}
        )
        if (
            channel_classification.get("classification") == "direct_dm"
            and target_id
        ):
            exposure["recipient_person_id"] = target_id
            exposure["recipient_binding_basis"] = (
                "explicit_project_label"
                if target_label
                else "project_scoped_direct_dm_counterpart"
            )
            exposure["recipient_identity_scope"] = "project_relation_only"
            exposure["global_identity_alias_created"] = False
            decoded["exposure"] = exposure
        response = decoded["response"]

        event_source_ref = str(
            source.get("source_ref") or artifact_id
        ).strip()[:1600]
        event_revision = str(
            source.get("source_revision_id") or sha256
        ).strip().lower()[:500]
        canonical_group_id = str(
            source.get("canonical_group_id") or ""
        ).strip()
        episode_id = str(source.get("episode_id") or "").strip()
        if not episode_id:
            episode_id = (
                "lt-episode:" + canonical_group_id
                if canonical_group_id
                else (
                    artifact_id
                    + ":packet:"
                    + str(
                        source.get("event_sequence")
                        or source.get("packet_index")
                        or "0"
                    )
                )
            )[:500]
        longitudinal_anchor_id = str(
            source.get("longitudinal_anchor_id")
            or ("episode-anchor:" + episode_id)
        ).strip()[:500]
        episode_definition = (
            episode_by_id.get(episode_id)
            if isinstance(episode_by_id.get(episode_id), dict)
            else {}
        )
        if episode_id not in materialized_episode_ids:
            episode_record = relational_store.record_evidence_episode(
                relation_id=relation_id,
                episode_id=episode_id,
                source_kind="learning_thor_interaction",
                source_ref=str(
                    episode_definition.get("source_ref")
                    or event_source_ref
                )[:1600],
                source_revision_id=str(
                    episode_definition.get("source_revision_id")
                    or event_revision
                ).lower()[:500],
                longitudinal_anchor_id=longitudinal_anchor_id,
                member_count=max(
                    1,
                    int(
                        episode_definition.get("member_count")
                        or source.get("episode_member_count")
                        or 1
                    ),
                ),
                grouping_basis=str(
                    episode_definition.get("grouping_basis")
                    or (
                        "canonical_decode_group"
                        if canonical_group_id
                        else "packet_group"
                    )
                ),
                event_time_start=(
                    episode_definition.get("event_time_start")
                    or event_time
                ),
                event_time_end=(
                    episode_definition.get("event_time_end")
                    or event_time
                ),
                longitudinal_anchor_credit=float(
                    episode_definition.get(
                        "longitudinal_anchor_credit"
                    )
                    or 1.0
                ),
                runtime_eligible=runtime_eligible,
                metadata={
                    "source_project": "Learning Thor",
                    "canonical_group_id": canonical_group_id or None,
                    "canonical_reference_path": (
                        source.get("canonical_reference_path")
                    ),
                    "linked_screenshot_names": (
                        source.get("linked_screenshot_names") or []
                    ),
                    "linked_screenshot_archive_refs": (
                        source.get("linked_screenshot_archive_refs") or []
                    ),
                    "cross_day_replication_required_for_new_anchor": True,
                    "turns_in_same_episode_are_independent_anchors": False,
                },
                actor=str(actor or "owner-admin"),
            )
            episode_records.append(episode_record)
            materialized_episode_ids.add(episode_id)

        event = relational_store.record_event(
            relation_id=relation_id,
            source_kind="learning_thor_interaction",
            source_ref=event_source_ref,
            source_revision_id=event_revision,
            evidence_unit_id=key,
            event_time=event_time,
            available_to_engine_at=reviewed_at or event_time,
            event_timezone=source.get("source_timezone"),
            source_tier=source_tier,
            modality=str(source.get("modality") or "text"),
            summary=(
                "Reviewed Learning Thor interaction observation "
                + key
                + " from "
                + relative_path
            )[:8000],
            event_origin=event_origin,
            runtime_eligible=runtime_eligible,
            episode_id=episode_id,
            channel=channel,
            actor_person_id=speaker_id,
            target_person_id=target_id,
            coverage={
                "interaction_decoder_schema": decoded.get("schema"),
                "speaker_label": speaker_label,
                "target_label": target_label or None,
                "reply_to": source.get("reply_to"),
                "channel_classification": decoded.get(
                    "channel_classification"
                ),
                "telegram_exposure": decoded.get("exposure"),
                "telegram_presence": decoded.get("presence"),
                "contextual_telemetry_governance": contextual_governance,
                "screenshot_archive_links": source.get(
                    "linked_screenshot_archive_refs"
                ) or [],
                "telegram_reply_target": decoded.get("reply_target"),
                "telegram_ambiguous_adjacency": decoded.get(
                    "adjacency"
                ),
                "telegram_delivery": decoded.get("delivery"),
                "telegram_checkmark_count": (
                    decoded.get("delivery") or {}
                ).get("checkmark_count"),
                "telegram_delivery_capture_state": (
                    decoded.get("delivery") or {}
                ).get("capture_state"),
                "telegram_delivery_source_confidence": source.get(
                    "delivery_source_confidence"
                ),
                "telegram_read_receipts": decoded.get(
                    "read_receipts"
                ),
                "telegram_seen_at": (
                    decoded.get("read_receipts") or {}
                ).get("earliest_seen_at"),
                "directedness_basis": decoded.get("directedness_basis"),
                "reciprocity_basis": decoded.get("reciprocity_basis"),
                "initiator_basis": decoded.get("initiator_basis"),
                "sustain_basis": decoded.get("sustain_basis"),
                "runtime_eligible": runtime_eligible,
                "raw_source": raw_source,
                "raw_text_schema": (
                    source.get("raw_text_schema")
                    or (
                        "MSC-EVIDENCE-RAW-TEXT-1.0"
                        if exact_text is not None
                        else None
                    )
                ),
                "raw_text_sha256": exact_text_sha256,
                "raw_text_normalization_performed": bool(
                    source.get("normalization_performed", False)
                ),
                "text_correction_membership": (
                    correction_membership.get(key) or []
                ),
                "text_correction_independent_relational_evidence": (
                    not bool(correction_membership.get(key))
                ),
                "derived_runtime_copy": bool(
                    policy.get("derived_runtime_copy")
                ),
                "episode_id": episode_id,
                "episode_member_index": source.get(
                    "episode_member_index"
                ),
                "episode_member_count": source.get(
                    "episode_member_count"
                ),
                "longitudinal_anchor_id": longitudinal_anchor_id,
                "longitudinal_replication_unit": "episode",
                "episode_longitudinal_anchor_credit": 1.0,
                "turn_incremental_longitudinal_credit": 0.0,
                "turns_in_same_episode_are_independent_anchors": False,
            },
            source_cursor={
                "migration_plan_id": binding.get("plan_id"),
                "job_id": job_id,
                "artifact_id": artifact_id,
                "raw_source_artifact_id": artifact_id,
                "relative_path": relative_path,
                "observation_key": key,
                "canonical_reference_path": source.get(
                    "canonical_reference_path"
                ),
                "canonical_group_id": source.get("canonical_group_id"),
                "episode_id": episode_id,
                "longitudinal_anchor_id": longitudinal_anchor_id,
                "episode_member_index": source.get(
                    "episode_member_index"
                ),
                "episode_member_count": source.get(
                    "episode_member_count"
                ),
                "packet_index": source.get("packet_index"),
                "message_index": source.get("message_index"),
            },
            metadata={
                "source_project": "Learning Thor",
                "message_text": exact_text,
                "message_text_role": "legacy_compatibility_copy",
                "raw_text_payload_authority": "evidence_text_payloads",
                "raw_text_schema": (
                    source.get("raw_text_schema")
                    or (
                        "MSC-EVIDENCE-RAW-TEXT-1.0"
                        if exact_text is not None
                        else None
                    )
                ),
                "raw_text_sha256": exact_text_sha256,
                "source_status": source.get("status"),
                "source_time_precision": source.get(
                    "source_time_precision"
                ),
                "source_timezone": source.get("source_timezone"),
                "content_origin": source.get("content_origin"),
                "contextual_telemetry_governance": contextual_governance,
                "canonical_reference_path": source.get(
                    "canonical_reference_path"
                ),
                "canonical_group_id": source.get("canonical_group_id"),
                "linked_screenshot_names": source.get(
                    "linked_screenshot_names"
                ) or [],
                "linked_screenshot_archive_refs": source.get(
                    "linked_screenshot_archive_refs"
                ) or [],
                "episode_id": episode_id,
                "longitudinal_anchor_id": longitudinal_anchor_id,
                "longitudinal_replication_unit": "episode",
                "episode_longitudinal_anchor_credit": 1.0,
                "turn_incremental_longitudinal_credit": 0.0,
                "decoder": decoded,
                "owner_approved_source": True,
                "live_runtime_exclusion_reason": (
                    None
                    if runtime_eligible
                    else (
                        "derived/recovered Learning Thor interaction source "
                        "is non-live by source policy"
                    )
                ),
                "migration_semantics": {
                    "semantic_text_interpretation_performed": False,
                    "wall_values_auto_applied": False,
                    "calibration_auto_applied": False,
                    "gate_state_mutated": False,
                    "consent_inferred": False,
                    "partner_selection_inferred": False,
                    "enactment_inferred": False,
                },
            },
            actor=str(actor or "owner-admin"),
        )
        events.append(event)
        event_by_observation_key[key] = event

        if exact_text is not None:
            text_record = relational_store.record_text_evidence(
                relation_id=relation_id,
                event_id=event["event_id"],
                raw_text=exact_text,
                content_origin=str(
                    source.get("content_origin")
                    or policy.get("content_origin")
                    or "learning_thor_message_source"
                ),
                expected_sha256=exact_text_sha256,
                actor=str(actor or "owner-admin"),
            )
            text_records.append(text_record)

        action = relational_store.record_action_observation(
            relation_id=relation_id,
            event_id=event["event_id"],
            domain="interaction",
            observed_or_received=(
                "received"
                if response.get("response_occurred") is True
                else "observed"
            ),
            confidence=1.0,
            actor_person_id=speaker_id,
            target_person_id=target_id,
            response_occurred=response.get("response_occurred"),
            response_mode=decoded.get("response_mode"),
            semantic_valence=response.get("semantic_valence"),
            comfort_state=decoded.get("comfort_state"),
            directedness=response.get("directedness"),
            reciprocity_level=response.get("reciprocity_level"),
            initiator=decoded.get("initiator"),
            sustain=decoded.get("sustain"),
            reinitiation=decoded.get("reinitiation"),
            escalation=decoded.get("escalation"),
            target_class=response.get("target_class"),
            constraint_state=decoded.get("constraint_state"),
            gate_effect=response.get("gate_effect"),
            content_intensity=response.get("content_intensity"),
            dyadic_intensity=response.get("dyadic_intensity"),
            trigger_dependency=decoded.get("trigger_dependency"),
            source_action_key=key,
            metadata={
                "source_project": "Learning Thor",
                "source_ref": event_source_ref,
                "source_revision_id": event_revision,
                "raw_source_artifact_id": artifact_id,
                "canonical_reference_path": source.get(
                    "canonical_reference_path"
                ),
                "canonical_group_id": source.get("canonical_group_id"),
                "linked_screenshot_names": source.get(
                    "linked_screenshot_names"
                ) or [],
                "linked_screenshot_archive_refs": source.get(
                    "linked_screenshot_archive_refs"
                ) or [],
                "episode_id": episode_id,
                "episode_member_index": source.get(
                    "episode_member_index"
                ),
                "episode_member_count": source.get(
                    "episode_member_count"
                ),
                "longitudinal_anchor_id": longitudinal_anchor_id,
                "longitudinal_replication_unit": "episode",
                "episode_longitudinal_anchor_credit": 1.0,
                "turn_incremental_longitudinal_credit": 0.0,
                "source_policy": policy,
                "channel_classification": decoded.get(
                    "channel_classification"
                ),
                "telegram_exposure": decoded.get("exposure"),
                "telegram_presence": decoded.get("presence"),
                "contextual_telemetry_governance": contextual_governance,
                "telegram_delivery": decoded.get("delivery"),
                "telegram_delivery_source_confidence": source.get(
                    "delivery_source_confidence"
                ),
                "telegram_read_receipts": decoded.get(
                    "read_receipts"
                ),
                "telegram_reply_target": decoded.get("reply_target"),
                "telegram_ambiguous_adjacency": decoded.get(
                    "adjacency"
                ),
                "text_correction_membership": (
                    correction_membership.get(key) or []
                ),
                "independent_relational_evidence": (
                    not bool(correction_membership.get(key))
                ),
                "decoder_schema": decoded.get("schema"),
                "directedness_basis": decoded.get("directedness_basis"),
                "reciprocity_basis": decoded.get("reciprocity_basis"),
                "initiator_basis": decoded.get("initiator_basis"),
                "sustain_basis": decoded.get("sustain_basis"),
                "semantic_text_interpretation_performed": False,
                "consent_inferred": False,
                "partner_selection_inferred": False,
                "enactment_inferred": False,
            },
            actor=str(actor or "owner-admin"),
        )
        actions.append(action)

    for descriptor in text_correction_candidates:
        original_event = event_by_observation_key.get(
            descriptor["prior_message_key"]
        )
        correction_event = event_by_observation_key.get(
            descriptor["correction_message_key"]
        )
        if original_event is None or correction_event is None:
            continue
        sequence_record = (
            relational_store.record_text_correction_sequence(
                relation_id=relation_id,
                sequence_key=descriptor["sequence_key"],
                original_event_id=original_event["event_id"],
                correction_event_id=correction_event["event_id"],
                classification=descriptor["classification"],
                interpretation_status=descriptor[
                    "interpretation_status"
                ],
                confidence=float(descriptor["confidence"]),
                normalized_interpretation=descriptor.get(
                    "normalized_interpretation"
                ),
                normalization_schema=descriptor.get(
                    "normalization_schema"
                ),
                target_span=descriptor.get("target_span"),
                basis=descriptor.get("basis"),
                actor=str(actor or "owner-admin"),
            )
        )
        text_correction_records.append(sequence_record)

    if not events:
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_no_bound_interactions",
            "materialized": False,
            "unresolved_source_labels": sorted(set(unresolved_labels)),
            "reason": (
                "no interaction observations resolved to the project-scoped "
                "canonical people binding"
            ),
        }
    return {
        "ok": True,
        "schema": SCHEMA,
        "status": ("materialized_story_availability_context" if story_context_count == len(events)
                   else "materialized_action_sensor_observations"),
        "materialized": True,
        "relation_id": relation_id,
        "artifact_id": artifact_id,
        "event_count": len(events),
        "action_observation_count": len(actions),
        "story_availability_context_count": story_context_count,
        "text_payload_count": len(text_records),
        "text_correction_sequence_count": len(
            text_correction_records
        ),
        "episode_count": len(episode_records),
        "longitudinal_anchor_count": len({
            str(item.get("longitudinal_anchor_id") or "")
            for item in episode_records
            if str(item.get("longitudinal_anchor_id") or "")
        }),
        "turn_incremental_longitudinal_credit": 0.0,
        "runtime_eligible_events": sum(
            1 for item in events if item.get("runtime_eligible")
        ),
        "deduplicated_events": sum(
            1 for item in events if item.get("deduplicated")
        ),
        "deduplicated_actions": sum(
            1 for item in actions if item.get("deduplicated")
        ),
        "deduplicated_text_payloads": sum(
            1 for item in text_records if item.get("deduplicated")
        ),
        "deduplicated_text_correction_sequences": sum(
            1
            for item in text_correction_records
            if item.get("deduplicated")
        ),
        "unresolved_source_labels": sorted(set(unresolved_labels)),
        "source_policy": policy,
        "writes": {
            "relational_evidence_events": True,
            "relational_evidence_episodes": bool(episode_records),
            "relational_action_observations": bool(actions),
            "exact_raw_text_payloads": bool(text_records),
            "text_correction_sequences": bool(
                text_correction_records
            ),
            "live_runtime_evidence": any(item.get("runtime_eligible") for item in events),
            "wall_state": False,
            "calibration_state": False,
            "gate_state": False,
        },
    }
