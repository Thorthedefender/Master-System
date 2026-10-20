"""Learning Thor derived chronology -> MSC Historian adapter.

This adapter expands reviewed Growth Engine timeline/event-ledger records and
historical reconstruction sections into native evidence-event chronology plus
temporal samples. The source is derived chronology, not raw interaction
evidence, so every imported event/sample is explicitly non-live.
"""
from __future__ import annotations

from typing import Any

from services.ingest.msc_source_tier import assign_source_tier, authoritative_source_tier


SCHEMA = "MSC-LEARNING-THOR-TIMELINE-MATERIALIZATION-1.0"
CANDIDATE_SCHEMA = "MSC-LT-TIMELINE-CANDIDATE-1.0"
REPLAY_SCHEMA = "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"


def materialize_learning_thor_timeline_candidate(
    candidate: dict[str, Any],
    *,
    migration_store: Any,
    relational_store: Any,
    relational_runtime: Any,
    actor: str,
) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be an object")
    payload = (
        candidate.get("payload")
        if isinstance(candidate.get("payload"), dict)
        else {}
    )
    timeline = (
        payload.get("timeline_candidate")
        if isinstance(payload.get("timeline_candidate"), dict)
        else {}
    )
    if (
        payload.get("schema") != REPLAY_SCHEMA
        or timeline.get("schema") != CANDIDATE_SCHEMA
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
    if timeline.get("status") != "candidate_ready":
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_incomplete_timeline",
            "materialized": False,
            "reason": "timeline candidate is incomplete",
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
            "job_id": job_id or None,
            "reason": "Learning Thor project has no canonical relation binding",
        }

    artifact_id = str(candidate.get("artifact_id") or "").strip()
    sha256 = str(candidate.get("artifact_sha256") or "").strip().lower()
    relative_path = str(candidate.get("relative_path") or artifact_id).strip()
    if not artifact_id or len(sha256) != 64 or not relative_path:
        raise ValueError("timeline candidate lacks artifact identity")

    events = timeline.get("events") if isinstance(timeline.get("events"), list) else []
    if not events:
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_empty_timeline",
            "materialized": False,
            "reason": "timeline candidate contains no usable chronology",
        }

    source_tier_assignment = payload.get("source_tier_assignment")
    if authoritative_source_tier(source_tier_assignment) is None:
        source_tier_assignment = assign_source_tier(
            declared_source_tier=payload.get("source_tier"),
            artifact_class=payload.get("artifact_class"),
            raw_source=bool(payload.get("raw_source")),
            trusted_manifest=bool(payload.get("trusted_manifest", True)),
            source_kind=(
                timeline.get("source_kind")
                or payload.get("replay_role")
            ),
            content_origin=payload.get("content_origin"),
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
                "historian materialization will not guess a tier"
            ),
        }

    reviewed_at = str(candidate.get("updated_at") or "").strip()
    event_ids: dict[str, str] = {}
    event_results = []
    for index, source_event in enumerate(events[:200], start=1):
        if not isinstance(source_event, dict):
            continue
        event_key = str(
            source_event.get("event_key") or f"event-{index}"
        ).strip()[:500]
        event_time = str(source_event.get("event_time") or "").strip()
        summary = str(source_event.get("summary") or "").strip()[:8000]
        if not event_key or not event_time or not summary:
            continue
        event = relational_store.record_event(
            relation_id=relation_id,
            source_kind="learning_thor_derived_timeline",
            source_ref=artifact_id,
            source_revision_id=sha256,
            evidence_unit_id=event_key[:500],
            event_time=event_time,
            available_to_engine_at=reviewed_at or event_time,
            source_tier=source_tier,
            modality="timeline_record",
            summary=summary,
            event_origin="migrated_legacy_derivation",
            runtime_eligible=False,
            episode_id=(artifact_id + ":" + event_key)[:500],
            channel=(
                str(source_event.get("channel") or "").strip()[:300]
                or None
            ),
            coverage={
                "artifact_class": payload.get("artifact_class"),
                "replay_role": payload.get("replay_role"),
                "timeline_source_kind": timeline.get("source_kind"),
                "legacy_record_type": source_event.get(
                    "legacy_record_type"
                ),
                "source_time_precision": source_event.get(
                    "source_time_precision"
                ),
                "source_timezone": source_event.get("source_timezone"),
                "historian_eligible": True,
                "runtime_eligible": False,
                "derived_chronology": True,
            },
            source_cursor={
                "migration_plan_id": binding.get("plan_id"),
                "job_id": job_id,
                "artifact_id": artifact_id,
                "relative_path": relative_path,
                "event_key": event_key,
            },
            metadata={
                "source_project": "Learning Thor",
                "source_status": source_event.get("source_status"),
                "context_regime": source_event.get("context_regime"),
                "source_timezone": source_event.get("source_timezone"),
                "owner_approved_source": True,
                "legacy_numeric_state_promoted": False,
                "live_runtime_exclusion_reason": (
                    "derived Learning Thor chronology is Historian-only; "
                    "raw interaction evidence is required for live state"
                ),
                "migration_semantics": {
                    "wall_values_auto_applied": False,
                    "calibration_auto_applied": False,
                    "gate_state_mutated": False,
                    "forecast_created": False,
                    "replay_reinfers": False,
                    "replay_recalibrates": False,
                },
            },
            actor=str(actor or "owner-admin"),
        )
        event_ids[event_key] = str(event.get("event_id") or "")
        event_results.append(event)

    if not event_results:
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_empty_timeline",
            "materialized": False,
            "reason": "timeline chronology did not contain complete event records",
        }

    sample_results = []
    samples = (
        timeline.get("temporal_samples")
        if isinstance(timeline.get("temporal_samples"), list)
        else []
    )
    for sample in samples[:300]:
        if not isinstance(sample, dict):
            continue
        event_key = str(sample.get("event_key") or "").strip()
        linked_event = event_ids.get(event_key)
        observed_at = str(sample.get("observed_at") or "").strip()
        sample_kind = str(sample.get("sample_kind") or "").strip()
        if not observed_at or not sample_kind:
            continue
        item = relational_runtime.record_temporal_sample(
            relation_id=relation_id,
            event_id=linked_event or None,
            channel=(
                str(sample.get("channel") or "").strip()[:300]
                or None
            ),
            context_regime=str(
                sample.get("context_regime") or "derived_timeline"
            )[:200],
            sample_kind=sample_kind[:200],
            sample_seconds=sample.get("sample_seconds"),
            eligible=False,
            exclusion_reason=(
                str(
                    sample.get("exclusion_reason")
                    or "derived_learning_thor_timeline_record"
                )[:1000]
            ),
            observed_at=observed_at,
        )
        sample_results.append(item)

    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_historian_chronology",
        "materialized": True,
        "relation_id": relation_id,
        "artifact_id": artifact_id,
        "timeline_source_kind": timeline.get("source_kind"),
        "event_count": len(event_results),
        "temporal_sample_count": len(sample_results),
        "deduplicated_events": sum(
            1 for item in event_results if item.get("deduplicated")
        ),
        "deduplicated_temporal_samples": sum(
            1 for item in sample_results if item.get("deduplicated")
        ),
        "runtime_eligible_events": 0,
        "writes": {
            "historian_evidence_events": True,
            "temporal_samples": bool(sample_results),
            "live_runtime_evidence": False,
            "wall_state": False,
            "calibration_state": False,
            "gate_state": False,
            "forecast": False,
        },
    }
