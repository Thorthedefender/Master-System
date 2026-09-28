"""Learning Thor reviewed interactions -> native MSC action-sensor state."""
from __future__ import annotations

from typing import Any

from services.relational.msc_interaction_decoder import (
    decode_interaction_observation,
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
    source_tier = str(
        policy.get("source_tier")
        or ("tier1" if raw_source else "tier2")
    ).strip().lower()
    if source_tier not in {"tier1", "tier2", "tier3"}:
        raise ValueError("unsupported interaction source tier")

    observations = (
        interaction.get("observations")
        if isinstance(interaction.get("observations"), list)
        else []
    )
    events = []
    actions = []
    unresolved_labels = []
    reviewed_at = str(candidate.get("updated_at") or "").strip()

    for index, source in enumerate(observations[:500], start=1):
        if not isinstance(source, dict):
            continue
        key = str(
            source.get("observation_key") or f"interaction-{index}"
        ).strip()[:500]
        event_time = str(source.get("event_time") or "").strip()
        speaker_label = str(source.get("speaker_label") or "").strip()
        speaker_id = _resolve_person(speaker_label, label_bindings)
        if not key or not event_time or not speaker_id:
            if speaker_label:
                unresolved_labels.append(speaker_label)
            continue

        target_label = str(source.get("target_label") or "").strip()
        target_id = _resolve_person(target_label, label_bindings)
        channel = str(source.get("channel") or "").strip() or None
        if (
            target_id is None
            and channel
            and channel.lower() in {
                "dm",
                "direct dm",
                "direct_dm",
                "telegram dm",
            }
        ):
            target_id = _other_bound_person(
                speaker_id,
                actor_id=actor_id,
                counterpart_id=counterpart_id,
            )

        decoder_input = {
            **source,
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
        response = decoded["response"]

        event = relational_store.record_event(
            relation_id=relation_id,
            source_kind="learning_thor_interaction",
            source_ref=artifact_id,
            source_revision_id=sha256,
            evidence_unit_id=key,
            event_time=event_time,
            available_to_engine_at=reviewed_at or event_time,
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
            episode_id=(
                artifact_id
                + ":packet:"
                + str(source.get("event_sequence") or source.get("packet_index") or "0")
            )[:500],
            channel=channel,
            actor_person_id=speaker_id,
            target_person_id=target_id,
            coverage={
                "interaction_decoder_schema": decoded.get("schema"),
                "speaker_label": speaker_label,
                "target_label": target_label or None,
                "reply_to": source.get("reply_to"),
                "directedness_basis": decoded.get("directedness_basis"),
                "reciprocity_basis": decoded.get("reciprocity_basis"),
                "initiator_basis": decoded.get("initiator_basis"),
                "sustain_basis": decoded.get("sustain_basis"),
                "runtime_eligible": runtime_eligible,
                "raw_source": raw_source,
                "derived_runtime_copy": bool(
                    policy.get("derived_runtime_copy")
                ),
            },
            source_cursor={
                "migration_plan_id": binding.get("plan_id"),
                "job_id": job_id,
                "artifact_id": artifact_id,
                "relative_path": relative_path,
                "observation_key": key,
                "packet_index": source.get("packet_index"),
                "message_index": source.get("message_index"),
            },
            metadata={
                "source_project": "Learning Thor",
                "message_text": source.get("text"),
                "source_status": source.get("status"),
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
                "source_ref": artifact_id,
                "source_revision_id": sha256,
                "source_policy": policy,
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
        "status": "materialized_action_sensor_observations",
        "materialized": True,
        "relation_id": relation_id,
        "artifact_id": artifact_id,
        "event_count": len(events),
        "action_observation_count": len(actions),
        "runtime_eligible_events": sum(
            1 for item in events if item.get("runtime_eligible")
        ),
        "deduplicated_events": sum(
            1 for item in events if item.get("deduplicated")
        ),
        "deduplicated_actions": sum(
            1 for item in actions if item.get("deduplicated")
        ),
        "unresolved_source_labels": sorted(set(unresolved_labels)),
        "source_policy": policy,
        "writes": {
            "relational_evidence_events": True,
            "relational_action_observations": True,
            "live_runtime_evidence": runtime_eligible,
            "wall_state": False,
            "calibration_state": False,
            "gate_state": False,
        },
    }
