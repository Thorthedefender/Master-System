"""Learning Thor control-state migration into the MSC Project Registry.

Approved allowlisted V2.2 control/state records become frozen historical project
references. They never mutate the current relational wall, active calibration,
or live runtime heads.
"""
from __future__ import annotations

from typing import Any


SCHEMA = "MSC-LEARNING-THOR-PROJECT-STATE-MATERIALIZATION-1.0"
CANDIDATE_SCHEMA = "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"

_STATE_KIND_BY_SCHEMA = {
    "LT-GE-BOOT-MANIFEST-1.4": "legacy_boot_manifest",
    "LT-GE-CURRENT-HEADS-1.1": "legacy_current_heads",
    "LT-GE-EOD-CLOSE-1.2": "legacy_eod_close",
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
    for key in ("as_of_local_date", "date"):
        value = str(data.get(key) or "").strip()
        if value:
            return value
    formal = data.get("formal_eod_head")
    if isinstance(formal, dict):
        value = str(formal.get("date") or "").strip()
        if value:
            return value
    return None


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
