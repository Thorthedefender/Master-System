"""Owner-approved Learning Thor relational replay materialization.

This module turns an approved Learning Thor replay candidate into immutable,
provenance-bearing relational evidence only when the migration already has an
explicit canonical relation binding and the trusted package provides a source
date. It never infers or writes wall/calibration numeric state.
"""
from __future__ import annotations

from typing import Any

from services.ingest.msc_source_tier import assign_source_tier, authoritative_source_tier


SCHEMA = "MSC-LEARNING-THOR-RELATIONAL-MATERIALIZATION-1.0"


def _source_tier_assignment(payload: dict[str, Any]) -> dict[str, Any]:
    existing = payload.get("source_tier_assignment")
    if authoritative_source_tier(existing) is not None:
        return existing
    return assign_source_tier(
        declared_source_tier=payload.get("source_tier"),
        artifact_class=payload.get("artifact_class"),
        raw_source=bool(payload.get("raw_source")),
        trusted_manifest=bool(payload.get("trusted_manifest", True)),
        source_kind=payload.get("replay_role"),
        content_origin=payload.get("content_origin"),
    )

_ALLOWED_CLASSES = {
    "RAW_SCREENSHOT",
    "RAW_SCREENSHOT_CURRENT_RECOVERED",
    "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
    "CURRENT_TIMELINE",
    "CURRENT_WALL_OR_RECALCULATION",
    "CANONICAL_HISTORICAL_RECONSTRUCTION",
    "CALIBRATION",
}

_RUNTIME_ELIGIBLE_CLASSES = {
    "RAW_SCREENSHOT",
}


def _runtime_eligible(payload: dict[str, Any]) -> bool:
    artifact_class = str(
        payload.get("artifact_class") or ""
    ).strip().upper()
    era = str(payload.get("era") or "").strip().upper()
    source_tier_assignment = _source_tier_assignment(payload)
    source_tier = authoritative_source_tier(
        source_tier_assignment
    )
    if artifact_class not in _RUNTIME_ELIGIBLE_CLASSES:
        return False
    if era.startswith("HISTORICAL"):
        return False
    if "RECOVERED" in artifact_class:
        return False
    if not bool(payload.get("raw_source")):
        return False
    if str(payload.get("evidence_credit") or "").strip().lower() in {
        "zero_additional_credit",
        "none",
    }:
        return False
    # Live relational analytics consume only reviewed direct/raw source evidence.
    # Derived/model/calibration tiers remain visible to historian/review but not
    # live runtime heads.
    return source_tier == "tier1"


def materialize_learning_thor_replay_candidate(
    candidate: dict[str, Any],
    *,
    migration_store: Any,
    relational_store: Any,
    actor: str,
) -> dict[str, Any]:
    """Materialize an approved replay candidate as relational evidence.

    Missing project binding or source time is a visible waiting state, not a
    guessed write and not an exception. Unexpected schema/state errors do fail.
    """
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be an object")
    payload = (
        candidate.get("payload")
        if isinstance(candidate.get("payload"), dict)
        else {}
    )
    if payload.get("schema") != "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0":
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

    artifact_class = str(payload.get("artifact_class") or "").strip().upper()
    if artifact_class not in _ALLOWED_CLASSES:
        raise ValueError("unsupported Learning Thor replay artifact class")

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
            "artifact_id": candidate.get("artifact_id"),
            "artifact_class": artifact_class,
            "reason": "Learning Thor migration has no canonical relational project binding",
        }

    event_time = str(payload.get("event_date_from_path") or "").strip()
    if not event_time:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_source_time",
            "materialized": False,
            "relation_id": relation_id,
            "artifact_id": candidate.get("artifact_id"),
            "artifact_class": artifact_class,
            "reason": "trusted package did not provide event_date_from_path",
        }

    artifact_id = str(candidate.get("artifact_id") or "").strip()
    sha256 = str(candidate.get("artifact_sha256") or "").strip().lower()
    relative_path = str(candidate.get("relative_path") or artifact_id).strip()
    if not artifact_id or not sha256 or not relative_path:
        raise ValueError("approved replay candidate is missing artifact identity")

    actor_person_id = str(binding.get("actor_person_id") or "").strip() or None
    counterpart_person_id = (
        str(binding.get("counterpart_person_id") or "").strip() or None
    )
    reviewed_at = str(candidate.get("updated_at") or "").strip() or event_time
    source_tier_assignment = _source_tier_assignment(payload)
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
            "artifact_class": artifact_class,
            "declared_source_tier": payload.get("source_tier"),
            "reason": (
                "Evidence Engine source-tier assignment is unresolved; "
                "materialization will not guess or promote a tier"
            ),
        }
    runtime_eligible = _runtime_eligible(payload)

    event = relational_store.record_event(
        relation_id=relation_id,
        source_kind="learning_thor_ingest_artifact",
        source_ref=artifact_id,
        source_revision_id=sha256,
        evidence_unit_id=artifact_id,
        event_time=event_time,
        available_to_engine_at=reviewed_at,
        event_timezone=(
            str(payload.get("source_timezone") or "").strip()
            or "America/Chicago"
        ),
        source_tier=source_tier,
        modality=(
            "image"
            if "SCREENSHOT" in artifact_class
            else "document"
        ),
        summary=(
            "Approved Learning Thor source evidence: "
            + relative_path
        ),
        event_origin="migrated_legacy_source",
        runtime_eligible=runtime_eligible,
        actor_person_id=(
            None if "SCREENSHOT" in artifact_class else actor_person_id
        ),
        target_person_id=(
            None if "SCREENSHOT" in artifact_class else counterpart_person_id
        ),
        coverage={
            "artifact_class": artifact_class,
            "replay_role": payload.get("replay_role"),
            "era": payload.get("era"),
            "raw_source": bool(payload.get("raw_source")),
            "evidence_credit": payload.get("evidence_credit"),
            "source_tier_assignment": source_tier_assignment,
            "runtime_eligible": runtime_eligible,
            "source_time_precision": (
                "date"
                if "SCREENSHOT" in artifact_class
                else "source_declared"
            ),
        },
        source_cursor={
            "migration_plan_id": binding.get("plan_id"),
            "job_id": job_id,
            "artifact_id": artifact_id,
            "relative_path": relative_path,
        },
        metadata={
            "source_project": "Learning Thor",
            "artifact_class": artifact_class,
            "replay_role": payload.get("replay_role"),
            "canonical_reference_paths": (
                payload.get("canonical_reference_paths") or []
            ),
            "canonical_interaction_decode_available": bool(
                payload.get(
                    "canonical_interaction_decode_available"
                )
            ),
            "source_time_precision": (
                "date"
                if "SCREENSHOT" in artifact_class
                else "source_declared"
            ),
            "source_person_labels": payload.get("source_person_labels") or [],
            "project_role_binding": {
                "actor_person_id": actor_person_id,
                "counterpart_person_id": counterpart_person_id,
                "source_aliases_mutated": False,
            },
            "runtime_eligible": runtime_eligible,
            "live_runtime_exclusion_reason": (
                None
                if runtime_eligible
                else "historical/recovered/derived/model evidence is preserved but cannot drive live V2.2 state"
            ),
            "migration_semantics": {
                "owner_approved_source": True,
                "historical_state_auto_applied": False,
                "wall_values_auto_applied": False,
                "calibration_auto_applied": False,
                "forecast_created": False,
                "replay_reinfers": False,
                "replay_recalibrates": False,
            },
        },
        actor=str(actor or "owner-admin"),
    )
    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_evidence",
        "materialized": True,
        "relation_id": relation_id,
        "event_id": event.get("event_id"),
        "deduplicated": bool(event.get("deduplicated")),
        "artifact_id": artifact_id,
        "artifact_class": artifact_class,
        "runtime_eligible": runtime_eligible,
        "event_count": 1,
        "runtime_eligible_events": 1 if runtime_eligible else 0,
        "writes": {
            "evidence_event": True,
            "wall_state": False,
            "calibration_state": False,
            "forecast": False,
        },
    }
