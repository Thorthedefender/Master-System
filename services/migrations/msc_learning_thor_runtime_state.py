"""Translate reviewed Learning Thor runtime/writeback state into MSC lineage.

Legacy runtime and writeback documents remain frozen Project Registry history.
This adapter extracts only bounded control-plane lineage, receipt references,
feature status, head references, persistence/readback metadata, and verification
signals. Legacy receipts are references; they are never inserted as native MSC
runtime receipts or represented as MSC-generated runs.
"""
from __future__ import annotations

from typing import Any


SCHEMA = "MSC-LEARNING-THOR-RUNTIME-CHECKPOINT-ADAPTER-1.0"
PROJECT_STATE_CANDIDATE_SCHEMA = "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"

SUPPORTED_SCHEMAS = {
    "LT-GE-RUNTIME-STATE-1.2": "runtime_state",
    "LT-GE-RUNTIME-STATE-1.3": "runtime_state",
    "LT-GE-RUNTIME-STATE-1.4": "runtime_state",
    "LT-GE-WRITEBACK-STATE-1.1": "writeback_state",
    "LT-GE-WRITEBACK-STATE-1.2": "writeback_state",
    "LT-GE-WRITEBACK-STATE-1.3": "writeback_state",
    "LT-GE-WRITEBACK-STATE-1.4": "writeback_state",
}

_PASS_MARKERS = {
    "PASS",
    "PASSED",
    "VERIFIED",
    "PASS_VERIFIED",
    "SUCCESS",
    "SUCCEEDED",
    "OK",
    "TRUE",
}
_FAIL_MARKERS = {
    "FAIL",
    "FAILED",
    "ERROR",
    "BLOCKED",
    "FALSE",
    "MISMATCH",
}
_REFERENCE_FIELDS = {
    "id",
    "head_id",
    "state_id",
    "snapshot_id",
    "close_id",
    "run_id",
    "receipt_id",
    "checkpoint_id",
    "date",
    "local_date",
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
_HEAD_KEYS = {
    "formal_eod_head": ("formal_eod_head", "formal_eod"),
    "current_timeline_head": (
        "current_timeline_head",
        "timeline_head",
    ),
    "current_live_wall_head": (
        "current_live_wall_head",
        "live_wall_head",
    ),
    "calibration_state_head": (
        "calibration_state_head",
        "calibration_head",
    ),
    "master_wall_overlay_head": (
        "master_wall_overlay_head",
        "master_wall_head",
    ),
    "weekly_goals_head": ("weekly_goals_head", "goals_head"),
}


def _key(value: Any) -> str:
    return "".join(
        char.lower()
        for char in str(value or "")
        if char.isalnum()
    )


def _walk(node: Any, depth: int = 0):
    if depth > 12:
        return
    if isinstance(node, dict):
        for key, value in node.items():
            yield str(key), value
            yield from _walk(value, depth + 1)
    elif isinstance(node, list):
        for value in node[:300]:
            yield from _walk(value, depth + 1)


def _values(data: dict[str, Any], aliases: tuple[str, ...]) -> list[Any]:
    normalized = {_key(value) for value in aliases}
    out = []
    for key, value in data.items():
        if _key(key) in normalized:
            out.append(value)
    for key, value in _walk(data):
        if _key(key) in normalized and value not in out:
            out.append(value)
    return out[:100]


def _scalar(value: Any) -> str | int | float | bool | None:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        clean = value.strip()
        return clean[:2000] if clean else None
    return None


def _first_scalar(
    data: dict[str, Any],
    aliases: tuple[str, ...],
) -> str | int | float | bool | None:
    for value in _values(data, aliases):
        safe = _scalar(value)
        if safe is not None:
            return safe
    return None


def _receipt_ref(value: Any) -> str | None:
    safe = _scalar(value)
    if safe is not None:
        text = str(safe).strip()
        return text[:1000] if text else None
    if not isinstance(value, dict):
        return None
    for key in (
        "receipt_id",
        "id",
        "receipt_ref",
        "writeback_receipt_id",
        "boot_receipt_id",
        "final_run_receipt_id",
    ):
        safe = _scalar(value.get(key))
        if safe is not None and str(safe).strip():
            return str(safe).strip()[:1000]
    return None


def _first_receipt(
    data: dict[str, Any],
    aliases: tuple[str, ...],
) -> str | None:
    for value in _values(data, aliases):
        ref = _receipt_ref(value)
        if ref:
            return ref
    return None


def _reference(value: Any) -> Any:
    safe = _scalar(value)
    if safe is not None:
        return safe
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


def _head_lineage(data: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for canonical, aliases in _HEAD_KEYS.items():
        values = _values(data, aliases)
        if not values:
            continue
        ref = _reference(values[0])
        if ref is not None:
            out[canonical] = ref
    return out


def _feature_status(data: dict[str, Any]) -> list[dict[str, Any]]:
    candidates = _values(
        data,
        (
            "feature_status",
            "feature_statuses",
            "feature_results",
            "features",
            "enabled_features",
        ),
    )
    if not candidates:
        return []
    raw = candidates[0]
    rows = []
    if isinstance(raw, dict):
        for key, value in list(raw.items())[:100]:
            if isinstance(value, dict):
                status = _scalar(
                    value.get("status")
                    or value.get("state")
                    or value.get("result")
                )
                owner = _scalar(value.get("owner"))
            else:
                status = _scalar(value)
                owner = None
            rows.append(
                {
                    "feature_key": str(key)[:300],
                    "status": str(status or "UNKNOWN")[:80],
                    "owner": str(owner)[:200] if owner else None,
                }
            )
    elif isinstance(raw, list):
        for item in raw[:100]:
            if not isinstance(item, dict):
                continue
            key = _scalar(
                item.get("feature_key")
                or item.get("feature")
                or item.get("key")
                or item.get("name")
                or item.get("id")
            )
            if key is None:
                continue
            status = _scalar(
                item.get("status")
                or item.get("state")
                or item.get("result")
            )
            owner = _scalar(item.get("owner"))
            rows.append(
                {
                    "feature_key": str(key)[:300],
                    "status": str(status or "UNKNOWN")[:80],
                    "owner": str(owner)[:200] if owner else None,
                }
            )
    return rows


def _bounded_metadata(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    allowed = {
        "status",
        "state",
        "verified",
        "readback_verified",
        "committed",
        "commit_status",
        "checkpoint_id",
        "receipt_id",
        "run_id",
        "updated_at",
        "written_at",
        "readback_at",
        "processed_through",
        "source_horizon",
        "runtime_horizon",
        "store",
        "storage",
        "version",
    }
    out = {}
    for key, child in value.items():
        key_text = str(key)
        if key_text not in allowed:
            continue
        safe = _scalar(child)
        if safe is not None:
            out[key_text] = safe
    return out


def _persistence(data: dict[str, Any]) -> dict[str, Any]:
    for value in _values(
        data,
        (
            "persistence",
            "persistence_state",
            "persistence_metadata",
            "writeback",
            "writeback_state",
            "readback",
            "checkpoint",
        ),
    ):
        bounded = _bounded_metadata(value)
        if bounded:
            return bounded
    return _bounded_metadata(data)


def _verification(data: dict[str, Any]) -> dict[str, Any]:
    evidence = []
    values = _values(
        data,
        (
            "verification",
            "readback_verification",
            "writeback_verification",
            "verified",
            "readback_verified",
            "persistence_verified",
            "final_run_receipt",
            "writeback_receipt",
        ),
    )
    for value in values[:30]:
        if isinstance(value, bool):
            evidence.append(value)
            continue
        if isinstance(value, str):
            evidence.append(value.strip()[:200])
            continue
        if isinstance(value, dict):
            for key in (
                "verified",
                "readback_verified",
                "ok",
                "status",
                "result",
                "verification_status",
            ):
                safe = _scalar(value.get(key))
                if safe is not None:
                    evidence.append(safe)
    verified = None
    for value in evidence:
        if isinstance(value, bool):
            if value is False:
                verified = False
                break
            verified = True
            continue
        marker = str(value).strip().upper()
        if marker in _FAIL_MARKERS:
            verified = False
            break
        if marker in _PASS_MARKERS and verified is None:
            verified = True
    return {
        "verified": verified,
        "evidence": evidence[:30],
    }


def _readback_verified(data: dict[str, Any]) -> bool:
    evidence: list[Any] = []
    for value in _values(
        data,
        (
            "readback_verification",
            "writeback_verification",
            "readback_verified",
        ),
    ):
        evidence.append(value)
    persistence_values = _values(
        data,
        (
            "persistence",
            "persistence_state",
            "persistence_metadata",
        ),
    )
    for value in persistence_values:
        if isinstance(value, dict):
            if "readback_verified" in value:
                evidence.append(value.get("readback_verified"))
            if "verification_status" in value:
                evidence.append(value.get("verification_status"))

    saw_pass = False
    for value in evidence:
        if isinstance(value, dict):
            for key in (
                "verified",
                "readback_verified",
                "ok",
                "status",
                "result",
                "verification_status",
            ):
                if key in value:
                    evidence.append(value.get(key))
            continue
        if isinstance(value, bool):
            if value is False:
                return False
            saw_pass = True
            continue
        marker = str(value or "").strip().upper()
        if marker in _FAIL_MARKERS:
            return False
        if marker in _PASS_MARKERS:
            saw_pass = True
    return saw_pass


def decode_learning_thor_runtime_checkpoint(
    data: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Learning Thor runtime/writeback state must be an object")
    source_schema = str(data.get("schema") or "").strip()
    state_kind = SUPPORTED_SCHEMAS.get(source_schema)
    if not state_kind:
        raise ValueError(
            "unsupported Learning Thor runtime/writeback schema: "
            + (source_schema or "<missing>")
        )

    local_date = _first_scalar(
        data,
        ("local_date", "as_of_local_date", "date"),
    )
    legacy_run_id = _first_scalar(
        data,
        ("run_id", "runtime_run_id", "final_run_id"),
    )
    source_status = _first_scalar(
        data,
        (
            "runtime_status",
            "run_status",
            "writeback_status",
            "status",
        ),
    )
    source_horizon = _first_scalar(
        data,
        (
            "source_horizon",
            "source_horizon_sequence",
            "runtime_horizon",
            "event_horizon",
            "processed_through",
        ),
    )
    boot_receipt_ref = _first_receipt(
        data,
        ("boot_receipt_id", "boot_receipt"),
    )
    writeback_receipt_ref = _first_receipt(
        data,
        (
            "writeback_receipt_id",
            "writeback_receipt",
            "final_run_receipt_id",
            "final_run_receipt",
            "final_receipt_id",
            "final_receipt",
        ),
    )
    feature_status = _feature_status(data)
    head_lineage = _head_lineage(data)
    persistence = _persistence(data)
    verification = _verification(data)

    missing = []
    if local_date is None or not str(local_date).strip():
        missing.append("local_date")
    if state_kind == "runtime_state":
        if not any(
            (
                legacy_run_id,
                source_horizon,
                boot_receipt_ref,
                feature_status,
                head_lineage,
                persistence,
            )
        ):
            missing.append("runtime_lineage")
    else:
        if not writeback_receipt_ref:
            missing.append("writeback_receipt")
        if not persistence:
            missing.append("persistence_metadata")
        if not _readback_verified(data):
            missing.append("verified_readback")

    complete = not missing
    return {
        "ok": complete,
        "schema": SCHEMA,
        "source_schema": source_schema,
        "state_kind": state_kind,
        "complete": complete,
        "missing_required": missing,
        "local_date": (
            str(local_date).strip()
            if local_date is not None
            else None
        ),
        "legacy_run_id": (
            str(legacy_run_id).strip()
            if legacy_run_id is not None
            else None
        ),
        "source_status": (
            str(source_status).strip().upper()
            if source_status is not None
            else "UNKNOWN"
        ),
        "source_horizon": (
            str(source_horizon).strip()
            if source_horizon is not None
            else None
        ),
        "receipt_refs": {
            "boot": boot_receipt_ref,
            "writeback": writeback_receipt_ref,
        },
        "feature_status": feature_status,
        "head_lineage": head_lineage,
        "persistence": persistence,
        "verification": verification,
        "native_run_claimed": False,
        "legacy_receipt_claimed_native": False,
    }


def materialize_learning_thor_runtime_checkpoint(
    candidate: dict[str, Any],
    *,
    migration_store: Any,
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
    if payload.get("schema") != PROJECT_STATE_CANDIDATE_SCHEMA:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    source_schema = str(payload.get("source_schema") or "").strip()
    if source_schema not in SUPPORTED_SCHEMAS:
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
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_incomplete_runtime_checkpoint",
            "materialized": False,
            "source_schema": source_schema,
            "missing_required": ["control_state_data"],
            "reason": "reviewed control-state candidate contains no complete data",
        }
    decoded = decode_learning_thor_runtime_checkpoint(data)
    if not decoded["complete"]:
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_incomplete_runtime_checkpoint",
            "materialized": False,
            "source_schema": source_schema,
            "state_kind": decoded["state_kind"],
            "missing_required": decoded["missing_required"],
            "reason": (
                "runtime/writeback state is missing required control-plane "
                "lineage or verified persistence evidence"
            ),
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

    artifact_id = str(candidate.get("artifact_id") or "").strip()
    revision = str(candidate.get("artifact_sha256") or "").strip().lower()
    if not artifact_id or len(revision) != 64:
        raise ValueError("runtime/writeback candidate lacks artifact identity")

    verification_state = (
        "VERIFIED"
        if decoded["verification"].get("verified") is True
        else (
            "FAILED"
            if decoded["verification"].get("verified") is False
            else "UNVERIFIED"
        )
    )
    usable_for_boot = (
        decoded["state_kind"] == "runtime_state"
        or verification_state == "VERIFIED"
    )
    item = relational_runtime.register_migration_checkpoint(
        relation_id=relation_id,
        source_ref=artifact_id,
        source_revision_id=revision,
        source_schema=source_schema,
        state_kind=decoded["state_kind"],
        local_date=decoded["local_date"],
        legacy_run_id=decoded["legacy_run_id"],
        source_status=decoded["source_status"],
        source_horizon=decoded["source_horizon"],
        receipt_refs=decoded["receipt_refs"],
        feature_status=decoded["feature_status"],
        head_lineage=decoded["head_lineage"],
        persistence=decoded["persistence"],
        verification_state=verification_state,
        verification=decoded["verification"],
        usable_for_boot=usable_for_boot,
        metadata={
            "source_project": "Learning Thor",
            "source_name": candidate.get("source_name"),
            "relative_path": candidate.get("relative_path"),
            "job_id": job_id,
            "migration_plan_id": binding.get("plan_id"),
            "owner_reviewed": True,
            "frozen_project_copy_retained": True,
            "legacy_receipts_are_references_only": True,
            "native_runtime_run_created": False,
        },
        actor=str(actor or "owner-admin"),
    )
    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_native_runtime_checkpoint",
        "materialized": True,
        "relation_id": relation_id,
        "checkpoint_id": item.get("checkpoint_id"),
        "deduplicated": bool(item.get("deduplicated")),
        "source_schema": source_schema,
        "state_kind": decoded["state_kind"],
        "verification_state": verification_state,
        "usable_for_boot": usable_for_boot,
        "legacy_run_id": decoded["legacy_run_id"],
        "source_horizon": decoded["source_horizon"],
        "receipt_refs": decoded["receipt_refs"],
        "writes": {
            "relational_migration_runtime_checkpoint": True,
            "native_runtime_run": False,
            "native_runtime_receipt": False,
            "live_runtime_heads": False,
            "relational_wall": False,
        },
    }
