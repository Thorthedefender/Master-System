"""Translate the exact Learning Thor V2.2 boot manifest into MSC-native boot inputs.

The legacy manifest is retained separately as frozen Project Registry history.
This adapter extracts only control-plane readiness from the exact allowlisted
LT-GE-BOOT-MANIFEST-1.4 schema and records a native Project boot profile with
source provenance. It never clones the legacy runtime.
"""
from __future__ import annotations

from typing import Any

from services.migrations.msc_learning_thor_project import CONTROL_PLANE_BINDINGS


SCHEMA = "MSC-LEARNING-THOR-BOOT-MANIFEST-ADAPTER-1.0"
SOURCE_SCHEMA = "LT-GE-BOOT-MANIFEST-1.4"
PROJECT_STATE_CANDIDATE_SCHEMA = "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"

_ROLE_ALIASES = {
    "DayRolloverManager": (
        "DayRolloverManager",
        "day_rollover_manager",
        "day rollover manager",
    ),
    "CurrentHeadResolver": (
        "CurrentHeadResolver",
        "current_head_resolver",
        "current head resolver",
    ),
    "FeatureRuntimeManager": (
        "FeatureRuntimeManager",
        "feature_runtime_manager",
        "feature runtime manager",
    ),
    "RuntimePersistenceManager": (
        "RuntimePersistenceManager",
        "runtime_persistence_manager",
        "runtime persistence manager",
    ),
}


def _normalized(value: Any) -> str:
    return "".join(
        char.lower()
        for char in str(value or "")
        if char.isalnum()
    )


def _manifest_terms(
    node: Any,
    path: tuple[str, ...] = (),
):
    if isinstance(node, dict):
        for key, value in node.items():
            key_text = str(key)
            yield path + (key_text,), key_text
            yield from _manifest_terms(value, path + (key_text,))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _manifest_terms(value, path + (str(index),))
    elif node is None or isinstance(node, (str, int, float, bool)):
        yield path, str(node)


def decode_learning_thor_boot_manifest(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Learning Thor boot manifest must be an object")
    source_schema = str(data.get("schema") or "").strip()
    if source_schema != SOURCE_SCHEMA:
        raise ValueError(
            "unsupported Learning Thor boot manifest schema: "
            + (source_schema or "<missing>")
        )

    terms = list(_manifest_terms(data))
    readiness = []
    declared_roles = []
    missing_roles = []
    native_bindings = {}
    for role, binding in CONTROL_PLANE_BINDINGS.items():
        aliases = {
            _normalized(value)
            for value in _ROLE_ALIASES.get(role, (role,))
            if _normalized(value)
        }
        declared_at = []
        for path, value in terms:
            normalized_value = _normalized(value)
            if any(alias in normalized_value for alias in aliases):
                location = ".".join(path)
                if location and location not in declared_at:
                    declared_at.append(location)
        declared = bool(declared_at)
        native_ready = bool(
            str(binding.get("implementation") or "").strip()
            and str(binding.get("binding") or "").strip()
        )
        ready = declared and native_ready
        if declared:
            declared_roles.append(role)
        if not ready:
            missing_roles.append(role)
        native_bindings[role] = {
            "implementation": binding.get("implementation"),
            "binding": binding.get("binding"),
        }
        readiness.append(
            {
                "legacy_role": role,
                "declared": declared,
                "declared_at": declared_at[:20],
                "native_binding_present": native_ready,
                "ready": ready,
                "implementation": binding.get("implementation"),
                "binding": binding.get("binding"),
            }
        )

    ready = not missing_roles
    top_level_fields = sorted(str(key) for key in data.keys())
    return {
        "ok": ready,
        "schema": SCHEMA,
        "source_schema": SOURCE_SCHEMA,
        "ready": ready,
        "source_manifest_fields": top_level_fields,
        "required_legacy_roles": list(CONTROL_PLANE_BINDINGS),
        "declared_legacy_roles": declared_roles,
        "missing_legacy_roles": missing_roles,
        "component_readiness": readiness,
        "runtime_inputs": {
            "runtime_kind": "relational_v2_2",
            "boot_mode": "learning_thor_migration_bootstrap",
            "control_plane": "msc_native",
            "source_manifest_schema": SOURCE_SCHEMA,
            "required_legacy_roles": list(CONTROL_PLANE_BINDINGS),
            "declared_legacy_roles": declared_roles,
            "native_bindings": native_bindings,
            "strict_requirements_satisfied": ready,
            "legacy_runtime_clone_required": False,
        },
    }


def materialize_learning_thor_boot_manifest(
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
            "status": "waiting_complete_boot_manifest",
            "materialized": False,
            "ready": False,
        }
    decoded = decode_learning_thor_boot_manifest(data)
    project_id = str(payload.get("project_id") or "learning-thor").strip()
    try:
        project_registry.get_project(project_id)
    except KeyError:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_project_registry",
            "materialized": False,
            "ready": False,
            "project_id": project_id,
        }

    artifact_id = str(candidate.get("artifact_id") or "").strip()
    source_sha256 = str(candidate.get("artifact_sha256") or "").strip().lower()
    if not artifact_id or len(source_sha256) != 64:
        raise ValueError("boot manifest candidate lacks artifact identity")

    profile = project_registry.record_boot_profile(
        project_id,
        source_artifact_id=artifact_id,
        source_sha256=source_sha256,
        source_schema=SOURCE_SCHEMA,
        status="ready" if decoded["ready"] else "incomplete",
        runtime_inputs=decoded["runtime_inputs"],
        component_readiness=decoded["component_readiness"],
        metadata={
            "source_project": "Learning Thor",
            "source_name": candidate.get("source_name"),
            "relative_path": candidate.get("relative_path"),
            "job_id": candidate.get("job_id"),
            "trusted_package_manifest": True,
            "owner_reviewed": True,
            "legacy_runtime_cloned": False,
            "source_manifest_fields": decoded["source_manifest_fields"],
            "missing_legacy_roles": decoded["missing_legacy_roles"],
        },
        actor=str(actor or "owner-admin"),
    )
    return {
        "ok": bool(decoded["ready"]),
        "schema": SCHEMA,
        "status": (
            "materialized_boot_profile_ready"
            if decoded["ready"]
            else "materialized_boot_profile_incomplete"
        ),
        "materialized": True,
        "ready": bool(decoded["ready"]),
        "project_id": project_id,
        "profile_id": profile.get("profile_id"),
        "deduplicated": bool(profile.get("deduplicated")),
        "source_schema": SOURCE_SCHEMA,
        "missing_legacy_roles": decoded["missing_legacy_roles"],
        "component_readiness": decoded["component_readiness"],
        "runtime_inputs": decoded["runtime_inputs"],
        "writes": {
            "project_boot_profile": True,
            "project_historical_state": False,
            "live_runtime_heads": False,
            "relational_wall": False,
            "calibration_state": False,
        },
    }
