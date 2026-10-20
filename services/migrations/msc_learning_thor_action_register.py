"""Learning Thor Current-Day Action Register migration adapter.

Legacy GE current-day registers are growth-runtime staging ledgers. They may
contain exact event packets, but the package explicitly classifies the files as
Thor-side runtime data, not independent counterpart relational evidence.

Owner approval therefore preserves a frozen project register only. No
relational event/action/wall write occurs from this adapter.
"""
from __future__ import annotations

from typing import Any


CANDIDATE_SCHEMA = "MSC-LT-CURRENT-DAY-ACTION-REGISTER-PROJECT-CANDIDATE-1.0"
MATERIALIZATION_SCHEMA = "MSC-LT-CURRENT-DAY-ACTION-REGISTER-MATERIALIZATION-1.0"


def materialize_trusted_current_day_action_register(
    *,
    register: dict[str, Any],
    artifact: dict[str, Any],
    job: dict[str, Any],
    project_registry: Any,
    actor: str = "ingest",
) -> dict[str, Any]:
    """Auto-preserve a trusted register as frozen project history only."""
    if not isinstance(register, dict):
        raise ValueError("register candidate must be an object")
    if register.get("status") != "candidate_ready":
        return {
            "ok": True,
            "schema": MATERIALIZATION_SCHEMA,
            "status": "waiting_complete_register",
            "materialized": False,
        }
    metadata = (
        artifact.get("metadata")
        if isinstance(artifact.get("metadata"), dict)
        else {}
    )
    package = (
        metadata.get("package")
        if isinstance(metadata.get("package"), dict)
        else {}
    )
    if (
        str(job.get("source_project") or "").strip().lower()
        != "learning thor"
        or not bool(package.get("trusted_package_manifest"))
    ):
        raise ValueError(
            "automatic current-day register preservation requires trusted Learning Thor source"
        )
    source_schema = str(register.get("source_schema") or "").strip()
    if not source_schema.startswith("LT-GE-CURRENT-DAY-EVENT-REGISTER-"):
        raise ValueError("unsupported current-day register schema")

    artifact_id = str(artifact.get("id") or "").strip()
    sha256 = str(artifact.get("sha256") or "").strip().lower()
    if not artifact_id or len(sha256) != 64:
        raise ValueError("trusted action register lacks artifact identity")
    project_id = "learning-thor"
    try:
        project_registry.get_project(project_id)
    except KeyError:
        project_registry.register_project(
            project_id=project_id,
            title="Learning Thor",
            project_kind="chatgpt_project_migration",
            source_project_label="Learning Thor",
            metadata={
                "native_artifact_index_active": True,
                "raw_bytes_owner": "ingest",
            },
            actor=actor,
        )

    state = project_registry.materialize_historical_state(
        project_id,
        state_kind="legacy_current_day_action_register",
        source_artifact_id=artifact_id,
        source_sha256=sha256,
        source_schema=source_schema,
        effective_date=(
            str(register.get("date") or "").strip()
            or str(package.get("event_date_from_path") or "").strip()
            or None
        ),
        payload=register,
        metadata={
            "source_project": "Learning Thor",
            "source_name": job.get("source_name"),
            "relative_path": artifact.get("relative_path"),
            "job_id": job.get("id") or artifact.get("job_id"),
            "trusted_package_manifest": True,
            "auto_preserved": True,
            "owner_semantic_review_required_for_relational_promotion": True,
            "counterpart_relational_evidence": False,
            "relational_event_written": False,
            "action_observation_written": False,
            "wall_state_mutated": False,
            "pending_or_unseen_becomes_evidence": False,
        },
        actor=actor,
    )
    return {
        "ok": True,
        "schema": MATERIALIZATION_SCHEMA,
        "status": "auto_preserved_frozen_action_register",
        "materialized": True,
        "project_id": project_id,
        "state_id": state.get("state_id"),
        "effective_date": state.get("effective_date"),
        "source_schema": source_schema,
        "deduplicated": bool(state.get("deduplicated")),
        "packet_count": int(register.get("packet_count") or 0),
        "complete_packet_count": int(
            register.get("complete_packet_count") or 0
        ),
        "pending_packet_count": int(
            register.get("pending_packet_count") or 0
        ),
        "writes": {
            "project_historical_state": True,
            "relational_event": False,
            "action_observation": False,
            "wall_state": False,
        },
    }


def materialize_current_day_action_register(
    candidate: dict[str, Any],
    *,
    project_registry: Any,
    actor: str,
) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be an object")
    payload = (
        candidate.get("payload")
        if isinstance(candidate.get("payload"), dict)
        else {}
    )
    if payload.get("schema") != CANDIDATE_SCHEMA:
        return {
            "ok": True,
            "schema": MATERIALIZATION_SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if str(candidate.get("status") or "").strip().lower() != "approved":
        return {
            "ok": True,
            "schema": MATERIALIZATION_SCHEMA,
            "status": "waiting_owner_approval",
            "materialized": False,
        }

    project_id = str(payload.get("project_id") or "learning-thor").strip()
    try:
        project_registry.get_project(project_id)
    except KeyError:
        return {
            "ok": True,
            "schema": MATERIALIZATION_SCHEMA,
            "status": "waiting_project_registry",
            "materialized": False,
            "project_id": project_id,
        }

    register = (
        payload.get("register")
        if isinstance(payload.get("register"), dict)
        else {}
    )
    if register.get("status") != "candidate_ready":
        return {
            "ok": True,
            "schema": MATERIALIZATION_SCHEMA,
            "status": "waiting_complete_register",
            "materialized": False,
            "project_id": project_id,
        }
    source_schema = str(register.get("source_schema") or "").strip()
    if not source_schema.startswith("LT-GE-CURRENT-DAY-EVENT-REGISTER-"):
        raise ValueError("unsupported Learning Thor current-day register schema")

    artifact_id = str(candidate.get("artifact_id") or "").strip()
    sha256 = str(candidate.get("artifact_sha256") or "").strip().lower()
    if not artifact_id or len(sha256) != 64:
        raise ValueError("action-register candidate lacks artifact identity")

    state = project_registry.materialize_historical_state(
        project_id,
        state_kind="legacy_current_day_action_register",
        source_artifact_id=artifact_id,
        source_sha256=sha256,
        source_schema=source_schema,
        effective_date=(
            str(register.get("date") or "").strip()
            or str(payload.get("event_date_from_path") or "").strip()
            or None
        ),
        payload=register,
        metadata={
            "source_project": "Learning Thor",
            "source_name": candidate.get("source_name"),
            "relative_path": candidate.get("relative_path"),
            "job_id": candidate.get("job_id"),
            "owner_reviewed": True,
            "growth_runtime_source": True,
            "counterpart_relational_evidence": False,
            "relational_event_written": False,
            "action_observation_written": False,
            "wall_state_mutated": False,
            "missing_fields_invented": False,
            "pending_or_unseen_becomes_evidence": False,
        },
        actor=str(actor or "owner-admin"),
    )
    return {
        "ok": True,
        "schema": MATERIALIZATION_SCHEMA,
        "status": "materialized_frozen_action_register",
        "materialized": True,
        "project_id": project_id,
        "state_id": state.get("state_id"),
        "effective_date": state.get("effective_date"),
        "source_schema": source_schema,
        "deduplicated": bool(state.get("deduplicated")),
        "packet_count": int(register.get("packet_count") or 0),
        "complete_packet_count": int(
            register.get("complete_packet_count") or 0
        ),
        "pending_packet_count": int(
            register.get("pending_packet_count") or 0
        ),
        "writes": {
            "project_historical_state": True,
            "relational_event": False,
            "action_observation": False,
            "wall_state": False,
        },
    }
