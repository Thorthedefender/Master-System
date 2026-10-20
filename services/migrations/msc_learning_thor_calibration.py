"""Learning Thor calibration and measurement-architecture migration.

The legacy promoted calibration is imported as immutable source lineage. It is
not treated as a runnable MSC calibration profile because the trusted source
does not declare a complete R1-R10 numeric lattice. The exact R6 mid/upper
measurement architecture in Current Heads may, after owner approval, seed
native calibration overlays without mutating the operational wall.
"""
from __future__ import annotations

import re
from typing import Any


SCHEMA = "MSC-LEARNING-THOR-CALIBRATION-ADAPTER-1.0"
SOURCE_CALIBRATION_SCHEMA = "LT-GE-CALIBRATION-STATE-1.0"
SOURCE_HEADS_SCHEMA = "LT-GE-CURRENT-HEADS-1.1"
PROJECT_STATE_CANDIDATE_SCHEMA = (
    "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"
)
LEGACY_R6 = "LT-MUAC-0.3_R6"
NATIVE_R6 = "MSC-MUAC-0.3_R6"
R6_COORDINATES = (
    "traffic",
    "availability",
    "openness",
    "willingness",
    "behavioral_selection",
    "formal_selection",
)
SOURCE_R6_COORDINATES = (
    "Traffic",
    "Availability",
    "Openness",
    "Willingness",
    "BehavioralSelection",
    "FormalSelection",
)


def decode_learning_thor_calibration_state(
    data: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Learning Thor calibration state must be an object")
    if str(data.get("schema") or "").strip() != SOURCE_CALIBRATION_SCHEMA:
        raise ValueError("unsupported Learning Thor calibration state schema")

    active = (
        data.get("active_action_threshold_calibration")
        if isinstance(data.get("active_action_threshold_calibration"), dict)
        else {}
    )
    validation = (
        data.get("validation")
        if isinstance(data.get("validation"), dict)
        else {}
    )
    version = str(
        active.get("version")
        or data.get("calibration_version")
        or ""
    ).strip()
    semantic_schema = str(active.get("semantic_schema") or "").strip()
    source_status = str(
        active.get("status")
        or validation.get("promotion_status")
        or data.get("status")
        or ""
    ).strip()
    source_horizon = str(
        active.get("timeline_horizon")
        or data.get("calibration_horizon")
        or data.get("promoted_calibration_horizon")
        or ""
    ).strip()
    if not all((version, semantic_schema, source_status, source_horizon)):
        raise ValueError(
            "calibration state requires version, semantic schema, status, and horizon"
        )

    replay = str(validation.get("historical_replay") or "").strip().upper()
    monotonic_s = str(
        validation.get("monotonic_S_lattice") or ""
    ).strip().upper()
    promoted = (
        "PROMOTED" in source_status.upper()
        or "PROMOTED" in str(
            validation.get("promotion_status") or ""
        ).upper()
    )
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_schema": SOURCE_CALIBRATION_SCHEMA,
        "version": version,
        "semantic_schema": semantic_schema,
        "source_status": source_status,
        "source_horizon": source_horizon,
        "legacy_promoted": promoted,
        "historical_replay_passed": replay == "PASS",
        "monotonic_s_lattice_passed": monotonic_s == "PASS",
        "known_frontiers": dict(data.get("known_frontiers") or {}),
        "write_rules": dict(data.get("write_rules") or {}),
        "promotion_policy": data.get("promotion_policy"),
        "active_source": {
            key: active.get(key)
            for key in (
                "name",
                "file_id",
                "formal_wall",
                "includes_prior_layers",
            )
            if active.get(key) is not None
        },
        "runnable_profile_complete": False,
        "runnable_profile_created": False,
        "incomplete_profile_reason": (
            "trusted legacy calibration does not declare a complete numeric "
            "R1-R10 lattice; MSC will not back-solve or invent one"
        ),
    }


def _measurement_tolerances(text: str) -> tuple[float, float, float]:
    value = str(text or "").strip()
    descriptive = re.search(
        r"±\s*(\d+(?:\.\d+)?)\s*descriptive\s+mid/upper\s+coordinates",
        value,
        re.IGNORECASE,
    )
    selection = re.search(
        r"BehavioralSelection\s+DC/REL/GI\s*±\s*(\d+(?:\.\d+)?)"
        r"\s*,\s*CH\s*±\s*(\d+(?:\.\d+)?)",
        value,
        re.IGNORECASE,
    )
    hard = re.search(
        r"evidence-hard\s+FormalSelection/Enactment\s+excluded",
        value,
        re.IGNORECASE,
    )
    if not descriptive or not selection or not hard:
        raise ValueError(
            "Current Heads lacks the exact R6 tolerance declaration"
        )
    return (
        float(descriptive.group(1)),
        float(selection.group(1)),
        float(selection.group(2)),
    )


def decode_learning_thor_r6_measurement_calibration(
    data: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Learning Thor Current Heads must be an object")
    if str(data.get("schema") or "").strip() != SOURCE_HEADS_SCHEMA:
        raise ValueError("unsupported Learning Thor Current Heads schema")

    mid = (
        data.get("mid_upper_calibration_head")
        if isinstance(data.get("mid_upper_calibration_head"), dict)
        else {}
    )
    if str(mid.get("version") or "").strip() != LEGACY_R6:
        raise ValueError("Current Heads does not declare LT-MUAC-0.3_R6")
    descriptive_tol, selection_tol, ch_selection_tol = (
        _measurement_tolerances(mid.get("default_tolerance"))
    )

    state = (
        data.get("current_live_state")
        if isinstance(data.get("current_live_state"), dict)
        else {}
    )
    if not state:
        formal = (
            data.get("formal_eod_head")
            if isinstance(data.get("formal_eod_head"), dict)
            else {}
        )
        state = (
            formal.get("state")
            if isinstance(formal.get("state"), dict)
            else {}
        )
    source_schema = state.get("upper_band_r6_schema")
    if list(source_schema or []) != list(SOURCE_R6_COORDINATES):
        raise ValueError("Current Heads R6 coordinate schema is missing or changed")

    overlays = []
    for node in ("DC", "REL", "GI", "CH"):
        vector = state.get(f"{node}_obs10_R6")
        if (
            not isinstance(vector, list)
            or len(vector) != 6
            or any(not isinstance(value, (int, float)) for value in vector)
        ):
            raise ValueError(f"Current Heads is missing exact {node}_obs10_R6")
        for index, coordinate in enumerate(R6_COORDINATES):
            if coordinate == "formal_selection":
                tolerance = 0.0
            elif coordinate == "behavioral_selection":
                tolerance = (
                    ch_selection_tol if node == "CH" else selection_tol
                )
            else:
                tolerance = descriptive_tol
            overlays.append(
                {
                    "node_key": node,
                    "coordinate_key": coordinate,
                    "center": float(vector[index]),
                    "tolerance": float(tolerance),
                    "evidence_hard": coordinate == "formal_selection",
                }
            )

    cutover = (
        data.get("upper_band_architecture_cutover")
        if isinstance(data.get("upper_band_architecture_cutover"), dict)
        else {}
    )
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_schema": SOURCE_HEADS_SCHEMA,
        "legacy_measurement_architecture": LEGACY_R6,
        "measurement_architecture": NATIVE_R6,
        "source_horizon": str(
            cutover.get("effective_horizon")
            or data.get("live_validation_horizon")
            or data.get("as_of_local_date")
            or ""
        ).strip(),
        "default_descriptive_tolerance": descriptive_tol,
        "behavioral_selection_tolerance": selection_tol,
        "ch_behavioral_selection_tolerance": ch_selection_tol,
        "formal_selection_tolerance": 0.0,
        "overlays": overlays,
        "overlay_count": len(overlays),
        "historical_frozen_heads_mutated": bool(
            cutover.get("historical_frozen_heads_mutated", False)
        ),
    }


def _payload(candidate: dict[str, Any]) -> dict[str, Any]:
    return (
        candidate.get("payload")
        if isinstance(candidate.get("payload"), dict)
        else {}
    )


def _relation_id(
    candidate: dict[str, Any],
    migration_store: Any,
) -> str:
    job_id = str(candidate.get("job_id") or "").strip()
    binding = migration_store.learning_thor_project_binding_for_job(job_id) or {}
    return str(binding.get("relation_id") or "").strip()


def materialize_learning_thor_calibration_candidate(
    candidate: dict[str, Any],
    *,
    migration_store: Any,
    calibration_registry: Any,
    actor: str,
) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be an object")
    payload = _payload(candidate)
    if payload.get("schema") != PROJECT_STATE_CANDIDATE_SCHEMA:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if str(payload.get("source_schema") or "").strip() != SOURCE_CALIBRATION_SCHEMA:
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
            "status": "waiting_complete_calibration_state",
            "materialized": False,
        }
    decoded = decode_learning_thor_calibration_state(data)
    relation_id = _relation_id(candidate, migration_store)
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
        raise ValueError("calibration candidate lacks artifact identity")

    lineage = calibration_registry.register_source_calibration(
        relation_id=relation_id,
        version=decoded["version"],
        semantic_schema=decoded["semantic_schema"],
        source_status=decoded["source_status"],
        source_kind="learning_thor_calibration_state",
        source_ref=artifact_id,
        source_revision_id=source_revision_id,
        source_horizon=decoded["source_horizon"],
        legacy_promoted=decoded["legacy_promoted"],
        payload={
            "source_schema": SOURCE_CALIBRATION_SCHEMA,
            "historical_replay_passed": decoded[
                "historical_replay_passed"
            ],
            "monotonic_s_lattice_passed": decoded[
                "monotonic_s_lattice_passed"
            ],
            "known_frontiers": decoded["known_frontiers"],
            "write_rules": decoded["write_rules"],
            "promotion_policy": decoded["promotion_policy"],
            "active_source": decoded["active_source"],
            "runnable_profile_complete": False,
            "incomplete_profile_reason": decoded[
                "incomplete_profile_reason"
            ],
            "legacy_promotion_is_source_lineage_only": True,
        },
        actor=str(actor or "owner-admin"),
    )
    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_calibration_source_lineage",
        "materialized": True,
        "relation_id": relation_id,
        "lineage_id": lineage.get("lineage_id"),
        "deduplicated": bool(lineage.get("deduplicated")),
        "version": decoded["version"],
        "legacy_promoted": decoded["legacy_promoted"],
        "runnable_profile_created": False,
        "writes": {
            "relational_calibration_source_lineage": True,
            "relational_calibration_profile": False,
            "relational_calibration_overlay": False,
            "relational_wall": False,
            "gates": False,
        },
    }


def materialize_learning_thor_r6_calibration_overlays(
    candidate: dict[str, Any],
    *,
    migration_store: Any,
    calibration_overlay: Any,
    actor: str,
) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be an object")
    payload = _payload(candidate)
    if payload.get("schema") != PROJECT_STATE_CANDIDATE_SCHEMA:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if str(payload.get("source_schema") or "").strip() != SOURCE_HEADS_SCHEMA:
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

    mid_head = (
        data.get("mid_upper_calibration_head")
        if isinstance(data.get("mid_upper_calibration_head"), dict)
        else {}
    )
    formal_head = (
        data.get("formal_eod_head")
        if isinstance(data.get("formal_eod_head"), dict)
        else {}
    )
    cutover = (
        data.get("upper_band_architecture_cutover")
        if isinstance(data.get("upper_band_architecture_cutover"), dict)
        else {}
    )
    live_state = (
        data.get("current_live_state")
        if isinstance(data.get("current_live_state"), dict)
        else {}
    )
    r6_declared = any(
        (
            str(mid_head.get("version") or "").strip() == LEGACY_R6,
            str(
                formal_head.get("measurement_architecture") or ""
            ).strip()
            == LEGACY_R6,
            str(cutover.get("version") or "").strip() == LEGACY_R6,
            bool(live_state.get("upper_band_r6_schema")),
        )
    )
    if not r6_declared:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "no_r6_measurement_calibration_present",
            "materialized": False,
        }

    decoded = decode_learning_thor_r6_measurement_calibration(data)
    if decoded["historical_frozen_heads_mutated"]:
        raise ValueError("R6 calibration source claims historical head mutation")

    relation_id = _relation_id(candidate, migration_store)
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
    source_ref = artifact_id + "@" + source_revision_id
    source_kind = "learning_thor_r6_measurement_calibration"

    current = calibration_overlay.state(relation_id, limit=500)
    existing = {
        (str(item.get("node_key")), str(item.get("coordinate_key")))
        for item in (current.get("overlays") or [])
        if item.get("source_kind") == source_kind
        and item.get("source_ref") == source_ref
    }
    created = []
    for spec in decoded["overlays"]:
        key = (spec["node_key"], spec["coordinate_key"])
        if key in existing:
            continue
        created.append(
            calibration_overlay.set_overlay(
                relation_id=relation_id,
                node_key=spec["node_key"],
                coordinate_key=spec["coordinate_key"],
                operational_center=spec["center"],
                calibration_center=spec["center"],
                calibration_tolerance=spec["tolerance"],
                sensor_status="CALIBRATED",
                measurement_architecture=NATIVE_R6,
                source_kind=source_kind,
                source_ref=source_ref,
                operational_snapshot_id=None,
                scale_min=0.0,
                scale_max=10.0,
                actor=str(actor or "owner-admin"),
            )
        )

    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_r6_calibration_overlays",
        "materialized": True,
        "relation_id": relation_id,
        "measurement_architecture": NATIVE_R6,
        "source_horizon": decoded["source_horizon"],
        "overlay_count_expected": decoded["overlay_count"],
        "overlay_count_created": len(created),
        "deduplicated": len(created) == 0,
        "writes": {
            "relational_calibration_overlay": bool(created),
            "relational_calibration_source_lineage": False,
            "relational_calibration_profile": False,
            "relational_wall": False,
            "historical_snapshots": False,
            "gates": False,
        },
    }
