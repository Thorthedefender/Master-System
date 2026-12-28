"""Learning Thor control-state migration into the MSC Project Registry.

Approved allowlisted V2.2 control/state records become frozen historical project
references. They never mutate the current relational wall, active calibration,
or live runtime heads.
"""
from __future__ import annotations

from typing import Any


SCHEMA = "MSC-LEARNING-THOR-PROJECT-STATE-MATERIALIZATION-1.0"
CANDIDATE_SCHEMA = "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"

_ARCHITECTURE_MAP = {
    "LT-MUAC-0.2": "MSC-MUAC-0.2",
    "LT-MUAC-0.3_R6": "MSC-MUAC-0.3_R6",
}

_STATE_KIND_BY_SCHEMA = {
    "LT-GE-BOOT-MANIFEST-1.4": "legacy_boot_manifest",
    "LT-GE-CURRENT-HEADS-1.1": "legacy_current_heads",
    "LT-GE-EOD-CLOSE-1.2": "legacy_eod_close",
    "LT-GE-CALIBRATION-STATE-1.0": "legacy_calibration_state",
    "LT-GE-DAILY-STATE-1.1": "legacy_daily_state",
    "LT-GE-DAILY-STATE-1.2": "legacy_daily_state",
    "LT-GE-RUNTIME-STATE-1.2": "legacy_runtime_state",
    "LT-GE-RUNTIME-STATE-1.3": "legacy_runtime_state",
    "LT-GE-RUNTIME-STATE-1.4": "legacy_runtime_state",
    "LT-GE-WRITEBACK-STATE-1.1": "legacy_writeback_state",
    "LT-GE-WRITEBACK-STATE-1.2": "legacy_writeback_state",
    "LT-GE-WRITEBACK-STATE-1.3": "legacy_writeback_state",
    "LT-GE-WRITEBACK-STATE-1.4": "legacy_writeback_state",
}


def state_kind_for_schema(schema: str) -> str | None:
    return _STATE_KIND_BY_SCHEMA.get(str(schema or "").strip())


def effective_date_for_state(data: dict[str, Any]) -> str | None:
    for key in (
        "as_of_local_date",
        "date",
        "calibration_horizon",
        "promoted_calibration_horizon",
    ):
        value = str(data.get(key) or "").strip()
        if value:
            return value
    formal = data.get("formal_eod_head")
    if isinstance(formal, dict):
        value = str(formal.get("date") or "").strip()
        if value:
            return value
    return None


def materialize_learning_thor_measurement_cutover(
    candidate: dict[str, Any],
    *,
    migration_store: Any,
    relational_store: Any,
    actor: str,
) -> dict[str, Any]:
    """Promote the explicit R6 architecture cutover, never wall values."""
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
            "status": "not_applicable",
            "materialized": False,
        }
    if str(candidate.get("status") or "").strip().lower() != "approved":
        return {
            "ok": True,
            "status": "waiting_owner_approval",
            "materialized": False,
        }
    if str(payload.get("source_schema") or "") != "LT-GE-CURRENT-HEADS-1.1":
        return {
            "ok": True,
            "status": "not_applicable",
            "materialized": False,
        }
    data = payload.get("data")
    if not isinstance(data, dict):
        return {
            "ok": True,
            "status": "waiting_complete_control_state",
            "materialized": False,
        }
    cutover = data.get("upper_band_architecture_cutover")
    if not isinstance(cutover, dict):
        return {
            "ok": True,
            "status": "no_measurement_cutover_present",
            "materialized": False,
        }
    if bool(cutover.get("historical_frozen_heads_mutated")):
        raise ValueError(
            "Learning Thor measurement cutover claims historical heads were mutated"
        )

    to_raw = str(cutover.get("version") or "").strip()
    mid_head = (
        data.get("mid_upper_calibration_head")
        if isinstance(data.get("mid_upper_calibration_head"), dict)
        else {}
    )
    from_raw = str(
        mid_head.get("supersedes_for_current_runtime") or ""
    ).strip()
    from_architecture = _ARCHITECTURE_MAP.get(from_raw)
    to_architecture = _ARCHITECTURE_MAP.get(to_raw)
    effective_at = str(cutover.get("effective_horizon") or "").strip()
    reason = str(cutover.get("reason") or "").strip()
    if not all(
        (
            from_architecture,
            to_architecture,
            effective_at,
            reason,
        )
    ):
        return {
            "ok": True,
            "status": "waiting_complete_measurement_cutover",
            "materialized": False,
            "from_legacy": from_raw or None,
            "to_legacy": to_raw or None,
            "effective_at": effective_at or None,
        }

    job_id = str(candidate.get("job_id") or "").strip()
    binding = migration_store.learning_thor_project_binding_for_job(job_id) or {}
    relation_id = str(binding.get("relation_id") or "").strip()
    if not relation_id:
        return {
            "ok": True,
            "status": "waiting_project_binding",
            "materialized": False,
        }

    artifact_id = str(candidate.get("artifact_id") or "").strip()
    item = relational_store.register_measurement_cutover(
        relation_id=relation_id,
        from_architecture=from_architecture,
        to_architecture=to_architecture,
        effective_at=effective_at,
        source_horizon=effective_at,
        reason=reason,
        source_kind="learning_thor_project_state",
        source_ref=artifact_id,
        actor=str(actor or "owner-admin"),
    )
    return {
        "ok": True,
        "status": "materialized_measurement_cutover",
        "materialized": True,
        "relation_id": relation_id,
        "cutover_id": item.get("cutover_id"),
        "deduplicated": bool(item.get("deduplicated")),
        "from_architecture": from_architecture,
        "to_architecture": to_architecture,
        "effective_at": effective_at,
        "historical_snapshots_rewritten": bool(
            item.get("historical_snapshots_rewritten")
        ),
        "writes": {
            "measurement_architecture_cutover": True,
            "historical_snapshots": False,
            "wall_state": False,
            "calibration_centers": False,
        },
    }


def materialize_learning_thor_project_state_candidate(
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

    project_id = str(payload.get("project_id") or "learning-thor").strip()
    try:
        project_registry.get_project(project_id)
    except KeyError:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_project_registry",
            "materialized": False,
            "project_id": project_id,
            "artifact_id": candidate.get("artifact_id"),
            "reason": "first-class project record has not been created yet",
        }

    source_schema = str(payload.get("source_schema") or "").strip()
    state_kind = state_kind_for_schema(source_schema)
    if not state_kind:
        raise ValueError("unsupported Learning Thor project-state schema")
    data = payload.get("data")
    if not isinstance(data, dict):
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_complete_control_state",
            "materialized": False,
            "project_id": project_id,
            "artifact_id": candidate.get("artifact_id"),
            "source_schema": source_schema,
            "reason": "control-state candidate was deferred or incomplete",
        }

    artifact_id = str(candidate.get("artifact_id") or "").strip()
    sha256 = str(candidate.get("artifact_sha256") or "").strip().lower()
    if not artifact_id or len(sha256) != 64:
        raise ValueError("project-state candidate lacks artifact identity")

    state = project_registry.materialize_historical_state(
        project_id,
        state_kind=state_kind,
        source_artifact_id=artifact_id,
        source_sha256=sha256,
        source_schema=source_schema,
        effective_date=(
            effective_date_for_state(data)
            or str(payload.get("event_date_from_path") or "").strip()
            or None
        ),
        payload=data,
        metadata={
            "source_project": "Learning Thor",
            "source_name": candidate.get("source_name"),
            "relative_path": candidate.get("relative_path"),
            "job_id": candidate.get("job_id"),
            "trusted_package_manifest": True,
            "owner_reviewed": True,
            "promoted_to_live_runtime": False,
            "relational_wall_mutated": False,
            "calibration_mutated": False,
            "runtime_heads_mutated": False,
        },
        actor=str(actor or "owner-admin"),
    )
    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_frozen_historical_reference",
        "materialized": True,
        "project_id": project_id,
        "state_id": state.get("state_id"),
        "state_kind": state_kind,
        "effective_date": state.get("effective_date"),
        "deduplicated": bool(state.get("deduplicated")),
        "artifact_id": artifact_id,
        "source_schema": source_schema,
        "writes": {
            "project_historical_state": True,
            "relational_wall": False,
            "calibration_state": False,
            "live_runtime_heads": False,
        },
    }
