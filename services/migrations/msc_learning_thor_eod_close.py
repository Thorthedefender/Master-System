"""Import the exact Learning Thor EOD close as historical-safe MSC EOD lineage.

The legacy formal wall remains in the frozen Project Registry source copy. This
adapter moves only verified close/checkpoint lineage and bounded historical
summary data into the MSC relational EOD side. The imported close is explicitly
marked as migrated legacy source and is never represented as an MSC-native EOD
close, snapshot, runtime run, or receipt.
"""
from __future__ import annotations

import datetime
from typing import Any


SCHEMA = "MSC-LEARNING-THOR-EOD-CLOSE-ADAPTER-1.0"
SOURCE_SCHEMA = "LT-GE-EOD-CLOSE-1.2"
PROJECT_STATE_CANDIDATE_SCHEMA = "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"

REQUIRED_FIELDS = (
    "date",
    "close_id",
    "source_horizon",
    "timeline_horizon",
    "formal_wall",
    "thor_growth_state",
    "weekly_goal_state",
    "feature_registry_version",
    "feature_outputs",
    "DC_obs10",
    "live_calibration_overlay",
    "temporal_learning_updates",
    "forecast_scoring",
    "floor_ratchet_decisions",
    "frontier_updates",
    "calibration_candidates",
    "unresolved_items",
    "open_cross_day_branches",
    "event_ledger_commit_horizon",
    "timeline_index_commit_horizon",
    "temporal_learning_commit_horizon",
    "runtime_state_commit_status",
    "formal_eod_head_promotion",
    "next_day_boot_checkpoint",
    "writeback_verification",
    "final_close_receipt",
)

_REFERENCE_KEYS = {
    "file_id",
    "library_file_id",
    "close_id",
    "receipt_id",
    "checkpoint_id",
    "status",
    "date",
    "source_horizon",
    "timeline_horizon",
}


def _clean(value: Any, limit: int = 2000) -> str:
    return str(value or "").strip()[:limit]


def _status(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("status", "result", "verification_status", "state"):
            candidate = _clean(value.get(key), 200)
            if candidate:
                return candidate.upper()
        if value.get("verified") is True or value.get("ok") is True:
            return "VERIFIED"
        return ""
    return _clean(value, 500).upper()


def _pass_verified(value: Any) -> bool:
    marker = _status(value)
    return bool(
        marker
        and (
            marker.startswith("PASS")
            or marker in {"VERIFIED", "SUCCESS", "SUCCEEDED", "OK"}
        )
    )


def _safe_refs(value: Any, depth: int = 0) -> Any:
    if depth > 6:
        return None
    if isinstance(value, dict):
        out = {}
        for key, child in value.items():
            key_text = str(key)
            if key_text in _REFERENCE_KEYS:
                if child is None or isinstance(child, (str, int, float, bool)):
                    out[key_text] = child
            elif isinstance(child, dict):
                nested = _safe_refs(child, depth + 1)
                if nested:
                    out[key_text] = nested
        return out
    return None


def decode_learning_thor_eod_close(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Learning Thor EOD close must be an object")
    if _clean(data.get("schema"), 180) != SOURCE_SCHEMA:
        raise ValueError("unsupported Learning Thor EOD close schema")

    missing = [key for key in REQUIRED_FIELDS if key not in data]
    invalid = []

    close_date = _clean(data.get("date"), 40)
    legacy_close_id = _clean(data.get("close_id"), 500)
    source_horizon = _clean(data.get("source_horizon"), 200)
    timeline_horizon = _clean(data.get("timeline_horizon"), 200)
    closed_at = _clean(data.get("closed_at"), 200) or None
    if not close_date:
        invalid.append("date")
        close_date_value = None
    else:
        try:
            close_date_value = datetime.date.fromisoformat(close_date)
        except ValueError:
            invalid.append("date")
            close_date_value = None
    if not legacy_close_id:
        invalid.append("close_id")
    if not source_horizon:
        invalid.append("source_horizon")
    if not timeline_horizon:
        invalid.append("timeline_horizon")

    formal_wall = data.get("formal_wall")
    if not isinstance(formal_wall, dict) or not formal_wall:
        invalid.append("formal_wall")
        formal_wall = {}
    for key in (
        "thor_growth_state",
        "weekly_goal_state",
        "feature_outputs",
        "live_calibration_overlay",
        "temporal_learning_updates",
        "forecast_scoring",
        "floor_ratchet_decisions",
        "frontier_updates",
        "calibration_candidates",
    ):
        if key in data and not isinstance(data.get(key), dict):
            invalid.append(key)
    for key in ("unresolved_items", "open_cross_day_branches"):
        if key in data and not isinstance(data.get(key), list):
            invalid.append(key)

    commit_horizons = {
        "event_ledger": _clean(data.get("event_ledger_commit_horizon"), 200),
        "timeline_index": _clean(data.get("timeline_index_commit_horizon"), 200),
        "temporal_learning": _clean(
            data.get("temporal_learning_commit_horizon"),
            200,
        ),
    }
    for key, value in commit_horizons.items():
        if not value:
            invalid.append(key + "_commit_horizon")

    runtime_commit_status = _status(data.get("runtime_state_commit_status"))
    if not _pass_verified(data.get("runtime_state_commit_status")):
        invalid.append("runtime_state_commit_status")

    promotion = (
        data.get("formal_eod_head_promotion")
        if isinstance(data.get("formal_eod_head_promotion"), dict)
        else {}
    )
    if not promotion or not _pass_verified(promotion):
        invalid.append("formal_eod_head_promotion")

    next_day = (
        data.get("next_day_boot_checkpoint")
        if isinstance(data.get("next_day_boot_checkpoint"), dict)
        else {}
    )
    next_day_date = _clean(next_day.get("date"), 40)
    next_day_status = _status(next_day.get("status"))
    prior_formal_eod = _clean(next_day.get("prior_formal_eod"), 40)
    if not next_day:
        invalid.append("next_day_boot_checkpoint")
    if close_date_value is not None:
        expected_next = (
            close_date_value + datetime.timedelta(days=1)
        ).isoformat()
        if next_day_date != expected_next:
            invalid.append("next_day_boot_checkpoint.date")
    if next_day_status not in {"PREPARED", "READY", "PASS_VERIFIED"}:
        invalid.append("next_day_boot_checkpoint.status")
    if prior_formal_eod != close_date:
        invalid.append("next_day_boot_checkpoint.prior_formal_eod")

    writeback_verification = data.get("writeback_verification")
    if not _pass_verified(writeback_verification):
        invalid.append("writeback_verification")
    final_receipt = _clean(data.get("final_close_receipt"), 1000)
    if not final_receipt:
        invalid.append("final_close_receipt")

    complete = not missing and not invalid
    historical_summary = {
        "thor_growth_state": data.get("thor_growth_state") or {},
        "weekly_goal_state": data.get("weekly_goal_state") or {},
        "feature_registry_version": _clean(
            data.get("feature_registry_version"),
            1000,
        ),
        "feature_outputs": data.get("feature_outputs") or {},
        "DC_obs10": data.get("DC_obs10"),
        "live_calibration_overlay": data.get("live_calibration_overlay") or {},
        "temporal_learning_updates": data.get("temporal_learning_updates") or {},
        "forecast_scoring": data.get("forecast_scoring") or {},
        "floor_ratchet_decisions": data.get("floor_ratchet_decisions") or {},
        "frontier_updates": data.get("frontier_updates") or {},
        "calibration_candidates": data.get("calibration_candidates") or {},
        "unresolved_items": data.get("unresolved_items") or [],
        "open_cross_day_branches": data.get("open_cross_day_branches") or [],
    }
    artifact_bindings = _safe_refs(
        data.get("artifact_bindings")
        or data.get("artifact_ids")
        or data.get("control_plane_library_ids")
        or {}
    ) or {}

    return {
        "ok": complete,
        "schema": SCHEMA,
        "source_schema": SOURCE_SCHEMA,
        "complete": complete,
        "missing_required": missing,
        "invalid_required": sorted(set(invalid)),
        "close_date": close_date or None,
        "legacy_close_id": legacy_close_id or None,
        "closed_at": closed_at,
        "source_horizon": source_horizon or None,
        "timeline_horizon": timeline_horizon or None,
        "commit_horizons": commit_horizons,
        "runtime_state_commit_status": runtime_commit_status or "UNKNOWN",
        "formal_head_promotion": {
            "status": _status(promotion) or "UNKNOWN",
            "refs": _safe_refs(promotion) or {},
        },
        "next_day_boot_checkpoint": {
            "date": next_day_date or None,
            "status": next_day_status or "UNKNOWN",
            "prior_formal_eod": prior_formal_eod or None,
        },
        "writeback_verification": {
            "status": _status(writeback_verification) or "UNKNOWN",
            "verified": _pass_verified(writeback_verification),
        },
        "final_close_receipt_ref": final_receipt or None,
        "historical_summary": historical_summary,
        "artifact_bindings": artifact_bindings,
        "formal_wall_present": bool(formal_wall),
        "formal_wall_keys": sorted(str(key) for key in formal_wall),
        "formal_wall_promoted": False,
        "native_eod_close_claimed": False,
        "native_runtime_receipt_claimed": False,
        "usable_for_next_day_boot": complete,
    }


def materialize_learning_thor_eod_close(
    candidate: dict[str, Any],
    *,
    migration_store: Any,
    relational_eod: Any,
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
    if _clean(payload.get("source_schema"), 180) != SOURCE_SCHEMA:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if _clean(candidate.get("status"), 80).lower() != "approved":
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
            "status": "rejected_incomplete_eod_close",
            "materialized": False,
            "missing_required": ["control_state_data"],
            "invalid_required": [],
            "reason": "reviewed EOD close candidate contains no complete data",
        }
    decoded = decode_learning_thor_eod_close(data)
    if not decoded["complete"]:
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_incomplete_eod_close",
            "materialized": False,
            "missing_required": decoded["missing_required"],
            "invalid_required": decoded["invalid_required"],
            "reason": (
                "Learning Thor EOD close failed the exact 1.2 close/writeback "
                "contract and cannot seed native boot lineage"
            ),
        }

    job_id = _clean(candidate.get("job_id"), 500)
    binding = migration_store.learning_thor_project_binding_for_job(job_id) or {}
    relation_id = _clean(binding.get("relation_id"), 500)
    if not relation_id:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_project_binding",
            "materialized": False,
        }

    artifact_id = _clean(candidate.get("artifact_id"), 1600)
    revision = _clean(candidate.get("artifact_sha256"), 64).lower()
    if not artifact_id or len(revision) != 64:
        raise ValueError("EOD close candidate lacks artifact identity")

    item = relational_eod.import_migration_close(
        relation_id=relation_id,
        source_ref=artifact_id,
        source_revision_id=revision,
        source_schema=SOURCE_SCHEMA,
        legacy_close_id=decoded["legacy_close_id"],
        close_date=decoded["close_date"],
        closed_at=decoded["closed_at"],
        source_horizon=decoded["source_horizon"],
        timeline_horizon=decoded["timeline_horizon"],
        commit_horizons=decoded["commit_horizons"],
        runtime_state_commit_status=decoded["runtime_state_commit_status"],
        formal_head_promotion=decoded["formal_head_promotion"],
        next_day_boot_checkpoint=decoded["next_day_boot_checkpoint"],
        writeback_verification=decoded["writeback_verification"],
        final_close_receipt_ref=decoded["final_close_receipt_ref"],
        historical_summary=decoded["historical_summary"],
        metadata={
            "source_project": "Learning Thor",
            "source_name": candidate.get("source_name"),
            "relative_path": candidate.get("relative_path"),
            "job_id": job_id,
            "migration_plan_id": binding.get("plan_id"),
            "owner_reviewed": True,
            "frozen_project_copy_retained": True,
            "artifact_bindings": decoded["artifact_bindings"],
            "formal_wall_present": decoded["formal_wall_present"],
            "formal_wall_keys": decoded["formal_wall_keys"],
            "formal_wall_promoted": False,
            "native_eod_close_claimed": False,
            "native_runtime_receipt_claimed": False,
        },
        actor=_clean(actor, 200) or "owner-admin",
    )
    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_historical_safe_eod_close",
        "materialized": True,
        "relation_id": relation_id,
        "migration_close_id": item.get("migration_close_id"),
        "checkpoint_id": (
            (item.get("next_day_checkpoint") or {}).get("checkpoint_id")
        ),
        "deduplicated": bool(item.get("deduplicated")),
        "legacy_close_id": decoded["legacy_close_id"],
        "close_date": decoded["close_date"],
        "next_day_date": decoded["next_day_boot_checkpoint"]["date"],
        "usable_for_next_day_boot": True,
        "writes": {
            "migration_eod_close": True,
            "migration_day_checkpoint": True,
            "native_eod_close": False,
            "native_snapshot": False,
            "native_runtime_receipt": False,
            "formal_wall": False,
        },
    }
