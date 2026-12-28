"""Translate reviewed Learning Thor Current Heads into an MSC-native runtime seed.

The exact legacy Current Heads object remains frozen in Project Registry. This
adapter copies only boot/head lineage and architecture references into the
Relational store. Legacy numeric wall/calibration values are deliberately not
promoted into live MSC state.
"""
from __future__ import annotations

from typing import Any


SCHEMA = "MSC-LEARNING-THOR-CURRENT-HEADS-ADAPTER-1.0"
SOURCE_SCHEMA = "LT-GE-CURRENT-HEADS-1.1"
PROJECT_STATE_CANDIDATE_SCHEMA = "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"

_ARCHITECTURE_MAP = {
    "LT-MUAC-0.2": "MSC-MUAC-0.2",
    "LT-MUAC-0.3_R6": "MSC-MUAC-0.3_R6",
}

_HEAD_REFERENCE_KEYS = (
    "current_timeline_head",
    "current_live_wall_head",
    "weekly_goals_head",
    "calibration_state_head",
    "master_wall_overlay_head",
    "current_day_daily_state",
    "current_day_event_register",
)
_REFERENCE_FIELDS = {
    "id",
    "head_id",
    "state_id",
    "snapshot_id",
    "close_id",
    "date",
    "as_of",
    "as_of_local_date",
    "horizon",
    "runtime_horizon",
    "source_horizon",
    "processed_through",
    "version",
    "schema",
    "status",
}


def _scalar(value: Any) -> str | int | float | bool | None:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        clean = value.strip()
        return clean[:1000] if clean else None
    return None


def _reference(value: Any) -> Any:
    scalar = _scalar(value)
    if scalar is not None:
        return scalar
    if not isinstance(value, dict):
        return None
    out = {}
    for key, child in value.items():
        key_text = str(key)
        if key_text in _REFERENCE_FIELDS:
            safe = _scalar(child)
            if safe is not None:
                out[key_text] = safe
    return out or None


def _runtime_horizon(data: dict[str, Any]) -> tuple[str, str]:
    for key in (
        "runtime_horizon",
        "current_runtime_horizon",
        "source_horizon",
        "current_timeline_horizon",
        "processed_through",
    ):
        value = _scalar(data.get(key))
        if isinstance(value, str) and value:
            return value, key
    for key in ("current_timeline_head", "runtime_head", "timeline_head"):
        value = data.get(key)
        if not isinstance(value, dict):
            continue
        for child_key in (
            "runtime_horizon",
            "source_horizon",
            "horizon",
            "processed_through",
            "as_of",
            "timestamp",
            "event_time",
        ):
            child = _scalar(value.get(child_key))
            if isinstance(child, str) and child:
                return child, f"{key}.{child_key}"
    as_of = str(data.get("as_of_local_date") or "").strip()
    return as_of, "as_of_local_date"


def decode_learning_thor_current_heads(
    data: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Learning Thor Current Heads must be an object")
    if str(data.get("schema") or "").strip() != SOURCE_SCHEMA:
        raise ValueError("unsupported Learning Thor Current Heads schema")

    as_of_local_date = str(data.get("as_of_local_date") or "").strip()
    formal = (
        data.get("formal_eod_head")
        if isinstance(data.get("formal_eod_head"), dict)
        else {}
    )
    formal_date = str(formal.get("date") or "").strip()
    legacy_architecture = str(
        formal.get("measurement_architecture")
        or data.get("measurement_architecture")
        or ""
    ).strip()
    measurement_architecture = _ARCHITECTURE_MAP.get(legacy_architecture)
    if not as_of_local_date or not formal_date or not measurement_architecture:
        raise ValueError(
            "Current Heads requires as_of_local_date, formal EOD date, "
            "and a supported measurement architecture"
        )

    cutover = (
        data.get("upper_band_architecture_cutover")
        if isinstance(data.get("upper_band_architecture_cutover"), dict)
        else {}
    )
    if bool(cutover.get("historical_frozen_heads_mutated")):
        raise ValueError(
            "Current Heads claims historical frozen heads were mutated"
        )
    cutover_version = str(cutover.get("version") or "").strip() or None
    cutover_architecture = (
        _ARCHITECTURE_MAP.get(cutover_version)
        if cutover_version
        else None
    )
    cutover_effective_at = (
        str(cutover.get("effective_horizon") or "").strip() or None
    )
    if cutover_version and not cutover_architecture:
        raise ValueError("unsupported Current Heads cutover architecture")

    runtime_horizon, runtime_horizon_source = _runtime_horizon(data)
    if not runtime_horizon:
        raise ValueError("Current Heads has no usable runtime horizon")

    formal_head = {
        "date": formal_date,
        "measurement_architecture": measurement_architecture,
        "legacy_measurement_architecture": legacy_architecture,
    }
    for key in ("close_id", "snapshot_id", "source_horizon", "runtime_horizon"):
        value = _scalar(formal.get(key))
        if value is not None:
            formal_head[key] = value

    boot_seed_fields = {}
    for key in _HEAD_REFERENCE_KEYS:
        value = _reference(data.get(key))
        if value is not None:
            boot_seed_fields[key] = value

    mid_upper = (
        data.get("mid_upper_calibration_head")
        if isinstance(data.get("mid_upper_calibration_head"), dict)
        else {}
    )
    calibration_version = str(mid_upper.get("version") or "").strip() or None

    return {
        "ok": True,
        "schema": SCHEMA,
        "source_schema": SOURCE_SCHEMA,
        "as_of_local_date": as_of_local_date,
        "formal_head": formal_head,
        "runtime_horizon": runtime_horizon,
        "runtime_horizon_source": runtime_horizon_source,
        "measurement_architecture": measurement_architecture,
        "legacy_measurement_architecture": legacy_architecture,
        "calibration_version": calibration_version,
        "cutover": {
            "legacy_version": cutover_version,
            "measurement_architecture": cutover_architecture,
            "effective_at": cutover_effective_at,
            "reason": str(cutover.get("reason") or "").strip() or None,
            "historical_frozen_heads_mutated": False,
        },
        "boot_seed_fields": boot_seed_fields,
        "legacy_numeric_state_promoted": False,
        "historical_freeze_preserved": True,
    }


def materialize_learning_thor_current_heads(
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
    if payload.get("schema") != PROJECT_STATE_CANDIDATE_SCHEMA:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if str(payload.get("source_schema") or "").strip() != SOURCE_SCHEMA:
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

    data = payload.get("data")
    if not isinstance(data, dict):
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_complete_current_heads",
            "materialized": False,
        }
    decoded = decode_learning_thor_current_heads(data)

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

    artifact_id = str(candidate.get("artifact_id") or "").strip()
    source_revision_id = str(
        candidate.get("artifact_sha256") or ""
    ).strip().lower()
    if not artifact_id or len(source_revision_id) != 64:
        raise ValueError("Current Heads candidate lacks artifact identity")

    item = relational_store.register_migration_head_seed(
        relation_id=relation_id,
        source_ref=artifact_id,
        source_revision_id=source_revision_id,
        source_schema=SOURCE_SCHEMA,
        as_of_local_date=decoded["as_of_local_date"],
        formal_head_date=decoded["formal_head"]["date"],
        runtime_horizon=decoded["runtime_horizon"],
        measurement_architecture=decoded["measurement_architecture"],
        cutover_effective_at=decoded["cutover"]["effective_at"],
        seed={
            "formal_head": decoded["formal_head"],
            "runtime_horizon_source": decoded["runtime_horizon_source"],
            "calibration_version": decoded["calibration_version"],
            "cutover": decoded["cutover"],
            "boot_seed_fields": decoded["boot_seed_fields"],
            "historical_freeze_preserved": True,
            "legacy_numeric_state_promoted": False,
        },
        metadata={
            "source_project": "Learning Thor",
            "source_name": candidate.get("source_name"),
            "relative_path": candidate.get("relative_path"),
            "job_id": job_id,
            "migration_plan_id": binding.get("plan_id"),
            "owner_reviewed": True,
            "frozen_project_copy_retained": True,
        },
        actor=str(actor or "owner-admin"),
    )
    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_native_current_heads_seed",
        "materialized": True,
        "relation_id": relation_id,
        "seed_id": item.get("seed_id"),
        "deduplicated": bool(item.get("deduplicated")),
        "as_of_local_date": decoded["as_of_local_date"],
        "runtime_horizon": decoded["runtime_horizon"],
        "measurement_architecture": decoded["measurement_architecture"],
        "cutover_effective_at": decoded["cutover"]["effective_at"],
        "writes": {
            "relational_migration_head_seed": True,
            "project_historical_state": False,
            "live_runtime_heads": False,
            "relational_wall": False,
            "calibration_state": False,
            "snapshot_coordinates": False,
        },
    }
