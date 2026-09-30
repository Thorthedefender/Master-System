"""Formal EOD Reconciliation for MSC Relational Calibration V2.2.

A formal close is a verified control-plane transaction, not merely a frozen
snapshot. It promotes an already-reviewed formal snapshot only after runtime
writeback, feature coverage, horizons, learning, forecasts and open branches
have been reconciled and read back.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import uuid
from typing import Any

from services.relational.msc_relational_calibration_store import RelationalCalibrationStore, now
from services.relational.msc_relational_runtime import FEATURE_REGISTRY

FORMAL_EOD_FREEZE_SCHEMA = "MSC-RELATIONAL-FORMAL-EOD-FREEZE-1.0"
FORMAL_EOD_FREEZE_ERROR = "MSC-RC-FORMAL-EOD-FREEZE-001"
NEXT_DAY_BOOT_CHECKPOINT_SCHEMA = "MSC-RELATIONAL-NEXT-DAY-BOOT-CHECKPOINT-1.0"
NEXT_DAY_BOOT_CHECKPOINT_ERROR = "MSC-RC-NEXT-DAY-CHECKPOINT-001"


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _decode(raw: str | None, default: Any) -> Any:
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


class RelationalEODCoordinator:
    def __init__(
        self,
        store: RelationalCalibrationStore,
        *,
        runtime: Any,
        growth: Any | None = None,
        calibration: Any | None = None,
        overlay: Any | None = None,
    ):
        self.store = store
        self.runtime = runtime
        self.growth = growth
        self.calibration = calibration
        self.overlay = overlay
        self._init_tables()

    def _init_tables(self) -> None:
        with self.store.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS relational_eod_records (
                    eod_record_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    close_date TEXT NOT NULL,
                    close_id TEXT NOT NULL,
                    runtime_run_id TEXT NOT NULL,
                    source_horizon_sequence INTEGER NOT NULL,
                    timeline_horizon_sequence INTEGER NOT NULL,
                    temporal_learning_horizon TEXT,
                    feature_outputs_json TEXT NOT NULL,
                    growth_state_json TEXT NOT NULL,
                    weekly_goal_state_json TEXT NOT NULL,
                    dc_obs10_json TEXT NOT NULL,
                    live_calibration_overlay_json TEXT NOT NULL,
                    temporal_learning_updates_json TEXT NOT NULL,
                    forecast_scoring_json TEXT NOT NULL,
                    floor_ratchet_decisions_json TEXT NOT NULL,
                    frontier_updates_json TEXT NOT NULL,
                    calibration_candidates_json TEXT NOT NULL,
                    unresolved_items_json TEXT NOT NULL,
                    open_cross_day_branches_json TEXT NOT NULL,
                    runtime_state_commit_status TEXT NOT NULL,
                    formal_eod_head_promotion_json TEXT NOT NULL,
                    next_day_boot_checkpoint_json TEXT NOT NULL,
                    writeback_verification_json TEXT NOT NULL,
                    final_close_receipt TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,close_date)
                );

                CREATE TABLE IF NOT EXISTS relational_formal_eod_freezes (
                    freeze_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    close_date TEXT NOT NULL,
                    close_id TEXT NOT NULL UNIQUE,
                    snapshot_id TEXT NOT NULL,
                    runtime_run_id TEXT NOT NULL,
                    source_horizon_sequence INTEGER NOT NULL,
                    source_horizon_json TEXT NOT NULL,
                    snapshot_sha256 TEXT NOT NULL,
                    freeze_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,close_date)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_formal_eod_freezes
                    ON relational_formal_eod_freezes(
                        relation_id,close_date DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_next_day_boot_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    prior_formal_eod_close_id TEXT NOT NULL,
                    prior_formal_eod_close_date TEXT NOT NULL,
                    formal_freeze_id TEXT NOT NULL,
                    formal_freeze_sha256 TEXT NOT NULL,
                    formal_snapshot_id TEXT NOT NULL,
                    formal_snapshot_sha256 TEXT NOT NULL,
                    prior_source_horizon_json TEXT NOT NULL,
                    required_boot_actions_json TEXT NOT NULL,
                    carry_forward_json TEXT NOT NULL,
                    open_cross_day_branches_json TEXT NOT NULL,
                    unresolved_items_json TEXT NOT NULL,
                    heads_json TEXT NOT NULL,
                    opening_instruction TEXT NOT NULL,
                    status TEXT NOT NULL,
                    checkpoint_sha256 TEXT NOT NULL,
                    consumed_run_id TEXT,
                    consumed_boot_receipt_id TEXT,
                    consumed_at TEXT,
                    boot_result_json TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,local_date)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_next_day_checkpoint
                    ON relational_next_day_boot_checkpoints(
                        relation_id,local_date DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_day_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    prior_formal_eod_close_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    consumed_at TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,local_date)
                );
                """
            )

    @staticmethod
    def _next_date(close_date: str) -> str:
        value = datetime.date.fromisoformat(str(close_date))
        return (value + datetime.timedelta(days=1)).isoformat()

    def _runtime_head(self, relation_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        with self.store.connect() as c:
            head = c.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
            if head is None:
                raise ValueError("formal EOD requires a verified runtime head")
            run = c.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE run_id=? AND relation_id=?
                """,
                (head["latest_run_id"], relation_id),
            ).fetchone()
            if run is None:
                raise ValueError("formal EOD runtime head does not resolve")
        return dict(head), dict(run)

    def _read_formal_freeze(
        self,
        relation_id: str,
        close_date: str,
    ) -> dict[str, Any] | None:
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_formal_eod_freezes
                WHERE relation_id=? AND close_date=?
                """,
                (relation_id, close_date),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["source_horizon"] = _decode(
            item.pop("source_horizon_json"), {}
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"), {}
        )
        return item

    def _formal_freeze_core(
        self,
        *,
        freeze_id: str,
        relation_id: str,
        close_date: str,
        close_id: str,
        snapshot_id: str,
        runtime_run_id: str,
        source_horizon_sequence: int,
        source_horizon: dict[str, Any],
        snapshot_sha256: str,
    ) -> dict[str, Any]:
        return {
            "schema": FORMAL_EOD_FREEZE_SCHEMA,
            "owner": "FormalClose",
            "freeze_id": freeze_id,
            "relation_id": relation_id,
            "close_date": close_date,
            "close_id": close_id,
            "snapshot_id": snapshot_id,
            "runtime_run_id": runtime_run_id,
            "source_horizon_sequence":
                int(source_horizon_sequence),
            "source_horizon": source_horizon,
            "snapshot_sha256": snapshot_sha256,
            "status": "FROZEN",
            "timeline_status":
                "FROZEN / FORMAL EOD CHRONOLOGY",
            "later_evidence_policy":
                "HISTORICAL_ADDENDUM_ONLY",
            "silent_rewrite_allowed": False,
            "unsourced_remainder_is_noncontact": False,
        }

    def _write_formal_freeze(
        self,
        *,
        relation_id: str,
        close_date: str,
        close_id: str,
        snapshot_id: str,
        runtime_run_id: str,
        source_horizon_sequence: int,
        source_horizon: dict[str, Any],
        actor: str,
    ) -> dict[str, Any]:
        existing = self._read_formal_freeze(
            relation_id, close_date
        )
        if existing is not None:
            if (
                existing["close_id"] != close_id
                or existing["snapshot_id"] != snapshot_id
                or existing["runtime_run_id"] != runtime_run_id
                or int(existing["source_horizon_sequence"])
                != int(source_horizon_sequence)
                or existing["source_horizon"] != source_horizon
            ):
                raise ValueError(
                    "formal EOD freeze conflicts with immutable close"
                )
            verified = self.verify_formal_freeze(
                relation_id=relation_id,
                close_date=close_date,
            )
            if not verified["ok"]:
                raise RuntimeError(
                    FORMAL_EOD_FREEZE_ERROR
                    + ": existing formal freeze failed verification"
                )
            existing["deduplicated"] = True
            return existing

        snapshot = self.store.get_snapshot(snapshot_id)
        if (
            snapshot.get("relation_id") != relation_id
            or not bool(snapshot.get("immutable"))
        ):
            raise RuntimeError(
                FORMAL_EOD_FREEZE_ERROR
                + ": formal snapshot is not immutable"
            )
        snapshot_sha256 = hashlib.sha256(
            _json(snapshot).encode("utf-8")
        ).hexdigest()
        freeze_id = "rel-formal-freeze-" + uuid.uuid4().hex
        core = self._formal_freeze_core(
            freeze_id=freeze_id,
            relation_id=relation_id,
            close_date=close_date,
            close_id=close_id,
            snapshot_id=snapshot_id,
            runtime_run_id=runtime_run_id,
            source_horizon_sequence=source_horizon_sequence,
            source_horizon=source_horizon,
            snapshot_sha256=snapshot_sha256,
        )
        freeze_sha256 = hashlib.sha256(
            _json(core).encode("utf-8")
        ).hexdigest()
        metadata = {
            "source_evidence":
                "Master Wall Formal EOD artifacts",
            "close_requested": True,
            "formal_close_is_immutable": True,
            "later_recovered_same_day_evidence":
                "historical_addendum_only",
            "same_day_reclose_mutation_allowed": False,
            "next_day_checkpoint_in_freeze_scope": False,
            "next_day_checkpoint_owner": "transaction 67",
            "late_evidence_addendum_owner": "transaction 68",
        }
        created_at = now()
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_formal_eod_freezes(
                    freeze_id,relation_id,close_date,close_id,
                    snapshot_id,runtime_run_id,
                    source_horizon_sequence,source_horizon_json,
                    snapshot_sha256,freeze_sha256,status,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    freeze_id,
                    relation_id,
                    close_date,
                    close_id,
                    snapshot_id,
                    runtime_run_id,
                    int(source_horizon_sequence),
                    _json(source_horizon),
                    snapshot_sha256,
                    freeze_sha256,
                    "FROZEN",
                    _json(metadata),
                    created_at,
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "FORMAL_EOD_FREEZE_RECORDED",
                "formal_eod_freeze",
                freeze_id,
                actor=actor,
                payload={
                    "close_date": close_date,
                    "close_id": close_id,
                    "snapshot_id": snapshot_id,
                    "runtime_run_id": runtime_run_id,
                    "source_horizon_sequence":
                        int(source_horizon_sequence),
                    "silent_rewrite_allowed": False,
                },
            )
        item = {
            **core,
            "freeze_sha256": freeze_sha256,
            "metadata": metadata,
            "created_at": created_at,
            "deduplicated": False,
        }
        verification = self.verify_formal_freeze(
            relation_id=relation_id,
            close_date=close_date,
        )
        if not verification["ok"]:
            raise RuntimeError(
                FORMAL_EOD_FREEZE_ERROR
                + ": formal freeze readback failed"
            )
        return item

    def verify_formal_freeze(
        self,
        *,
        relation_id: str,
        close_date: str,
    ) -> dict[str, Any]:
        freeze = self._read_formal_freeze(
            relation_id, close_date
        )
        if freeze is None:
            return {
                "ok": False,
                "schema": FORMAL_EOD_FREEZE_SCHEMA,
                "errors": ["missing_formal_freeze"],
            }
        with self.store.connect() as c:
            close_row = c.execute(
                """
                SELECT * FROM eod_closes
                WHERE relation_id=? AND close_date=?
                """,
                (relation_id, close_date),
            ).fetchone()
            record_row = c.execute(
                """
                SELECT close_id,runtime_run_id,
                       source_horizon_sequence,status
                FROM relational_eod_records
                WHERE relation_id=? AND close_date=?
                """,
                (relation_id, close_date),
            ).fetchone()
        errors: list[str] = []
        try:
            snapshot = self.store.get_snapshot(
                freeze["snapshot_id"]
            )
        except KeyError:
            snapshot = None
        snapshot_sha256 = (
            hashlib.sha256(
                _json(snapshot).encode("utf-8")
            ).hexdigest()
            if snapshot is not None
            else None
        )
        core = self._formal_freeze_core(
            freeze_id=freeze["freeze_id"],
            relation_id=freeze["relation_id"],
            close_date=freeze["close_date"],
            close_id=freeze["close_id"],
            snapshot_id=freeze["snapshot_id"],
            runtime_run_id=freeze["runtime_run_id"],
            source_horizon_sequence=int(
                freeze["source_horizon_sequence"]
            ),
            source_horizon=freeze["source_horizon"],
            snapshot_sha256=freeze["snapshot_sha256"],
        )
        expected_hash = hashlib.sha256(
            _json(core).encode("utf-8")
        ).hexdigest()
        if freeze["freeze_sha256"] != expected_hash:
            errors.append("freeze_hash_mismatch")
        if snapshot is None:
            errors.append("snapshot_missing")
        elif (
            snapshot_sha256 != freeze["snapshot_sha256"]
            or not bool(snapshot.get("immutable"))
        ):
            errors.append("snapshot_changed_after_freeze")
        if (
            close_row is None
            or str(close_row["close_id"]) != freeze["close_id"]
            or str(close_row["snapshot_id"])
            != freeze["snapshot_id"]
            or not bool(close_row["frozen"])
        ):
            errors.append("primitive_close_not_frozen")
        if (
            record_row is None
            or str(record_row["close_id"]) != freeze["close_id"]
            or str(record_row["runtime_run_id"])
            != freeze["runtime_run_id"]
            or int(record_row["source_horizon_sequence"])
            != int(freeze["source_horizon_sequence"])
            or str(record_row["status"]) != "PASS"
        ):
            errors.append("formal_record_mismatch")
        metadata = freeze.get("metadata") or {}
        if (
            freeze["status"] != "FROZEN"
            or metadata.get("formal_close_is_immutable")
            is not True
            or metadata.get(
                "same_day_reclose_mutation_allowed"
            )
            is not False
            or metadata.get(
                "later_recovered_same_day_evidence"
            )
            != "historical_addendum_only"
        ):
            errors.append("freeze_policy_mismatch")
        return {
            "ok": not errors,
            "schema": FORMAL_EOD_FREEZE_SCHEMA,
            "owner": "FormalClose",
            "freeze_id": freeze["freeze_id"],
            "close_id": freeze["close_id"],
            "snapshot_id": freeze["snapshot_id"],
            "status": freeze["status"],
            "freeze_sha256": freeze["freeze_sha256"],
            "snapshot_sha256": freeze["snapshot_sha256"],
            "errors": errors,
        }

    def _forecast_scoring(self, relation_id: str) -> dict[str, Any]:
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT forecast_id,status,evidence_cutoff,confidence,
                       outcome_json,error_score,resolved_at
                FROM forecasts
                WHERE relation_id=?
                ORDER BY created_at
                """,
                (relation_id,),
            ).fetchall()
        return {
            "forecasts": [
                {
                    **dict(row),
                    "outcome": _decode(row["outcome_json"], None),
                }
                for row in rows
            ],
            "resolved": sum(1 for row in rows if row["status"] == "resolved"),
            "open": sum(1 for row in rows if row["status"] != "resolved"),
            "frozen_forecasts_rewritten": False,
        }

    def _temporal_horizon(self, relation_id: str) -> str | None:
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT MAX(observed_at) AS horizon
                FROM relational_temporal_samples
                WHERE relation_id=? AND eligible=1
                """,
                (relation_id,),
            ).fetchone()
        return str(row["horizon"]) if row and row["horizon"] else None

    @staticmethod
    def _checkpoint_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "prior_source_horizon_json",
            "required_boot_actions_json",
            "carry_forward_json",
            "open_cross_day_branches_json",
            "unresolved_items_json",
            "heads_json",
            "boot_result_json",
        ):
            item[key[:-5]] = _decode(item.pop(key), None)
        item["schema"] = NEXT_DAY_BOOT_CHECKPOINT_SCHEMA
        item["owner"] = "CheckpointBuilder"
        item["date"] = item["local_date"]
        return item

    def _read_next_day_checkpoint(
        self,
        relation_id: str,
        local_date: str,
    ) -> dict[str, Any] | None:
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_next_day_boot_checkpoints
                WHERE relation_id=? AND local_date=?
                """,
                (relation_id, local_date),
            ).fetchone()
        return (
            self._checkpoint_item(row)
            if row is not None
            else None
        )

    def _checkpoint_core(
        self,
        *,
        checkpoint_id: str,
        relation_id: str,
        local_date: str,
        prior_formal_eod_close_id: str,
        prior_formal_eod_close_date: str,
        formal_freeze_id: str,
        formal_freeze_sha256: str,
        formal_snapshot_id: str,
        formal_snapshot_sha256: str,
        prior_source_horizon: dict[str, Any],
        required_boot_actions: list[str],
        carry_forward: dict[str, Any],
        open_cross_day_branches: list[dict[str, Any]],
        unresolved_items: list[str],
        heads: dict[str, Any],
        opening_instruction: str,
    ) -> dict[str, Any]:
        return {
            "schema": NEXT_DAY_BOOT_CHECKPOINT_SCHEMA,
            "owner": "CheckpointBuilder",
            "checkpoint_id": checkpoint_id,
            "relation_id": relation_id,
            "local_date": local_date,
            "date": local_date,
            "prior_formal_eod_close_id":
                prior_formal_eod_close_id,
            "prior_formal_eod_close_date":
                prior_formal_eod_close_date,
            "formal_freeze_id": formal_freeze_id,
            "formal_freeze_sha256": formal_freeze_sha256,
            "formal_snapshot_id": formal_snapshot_id,
            "formal_snapshot_sha256": formal_snapshot_sha256,
            "prior_source_horizon": prior_source_horizon,
            "required_boot_actions": required_boot_actions,
            "carry_forward": carry_forward,
            "open_cross_day_branches":
                open_cross_day_branches,
            "unresolved_items": unresolved_items,
            "heads": heads,
            "opening_instruction": opening_instruction,
            "status": "READY",
        }

    def _build_next_day_boot_checkpoint(
        self,
        *,
        checkpoint_id: str,
        relation_id: str,
        close_date: str,
        next_date: str,
        formal_eod_freeze: dict[str, Any],
        source_horizon_stamp: dict[str, Any],
        run_metadata: dict[str, Any],
        weekly_goal_state: dict[str, Any],
        calibration_candidates: list[dict[str, Any]],
        unresolved_items: list[str],
        open_cross_day_branches: list[dict[str, Any]],
        actor: str,
    ) -> dict[str, Any]:
        existing = self._read_next_day_checkpoint(
            relation_id, next_date
        )
        if existing is not None:
            verified = self.verify_next_day_boot_checkpoint(
                relation_id=relation_id,
                local_date=next_date,
            )
            if not verified["ok"]:
                raise RuntimeError(
                    NEXT_DAY_BOOT_CHECKPOINT_ERROR
                    + ": existing checkpoint failed verification"
                )
            existing["deduplicated"] = True
            return existing

        canonical_heads = (
            run_metadata.get("canonical_heads") or {}
        )
        source_heads = canonical_heads.get("heads") or {}
        heads = {
            "formal_eod": {
                "status": "RESOLVED",
                "head_id":
                    formal_eod_freeze["close_id"],
                "close_date": close_date,
                "snapshot_id":
                    formal_eod_freeze["snapshot_id"],
                "freeze_id":
                    formal_eod_freeze["freeze_id"],
                "freeze_sha256":
                    formal_eod_freeze["freeze_sha256"],
            },
            "current_timeline":
                source_heads.get("current_timeline"),
            "current_live_wall":
                source_heads.get("current_live_wall"),
            "weekly_goal": source_heads.get("weekly_goal"),
            "calibration": source_heads.get("calibration"),
        }
        required_boot_actions = [
            "resolve current heads",
            "verify prior formal EOD head and immutable freeze",
            "initialize current-day daily state and event register",
            "initialize or explicitly resolve current timeline and live wall heads",
            "carry weekly goal and calibration context without copying prior-day observations",
            "carry only open cross-day branches without inventing late prior-day non-contact",
        ]
        carry_forward = {
            "weekly_goal_state": weekly_goal_state,
            "calibration_candidates": calibration_candidates,
            "prior_day_observations_copied": False,
            "frozen_prior_day_reopened": False,
            "late_prior_day_noncontact_invented": False,
        }
        opening_instruction = (
            "Boot from the "
            + close_date
            + " formal EOD state. Do not reopen or reinterpret "
            + close_date
            + " unless later-recovered source is supplied through "
              "the versioned addendum path."
        )
        core = self._checkpoint_core(
            checkpoint_id=checkpoint_id,
            relation_id=relation_id,
            local_date=next_date,
            prior_formal_eod_close_id=
                formal_eod_freeze["close_id"],
            prior_formal_eod_close_date=close_date,
            formal_freeze_id=
                formal_eod_freeze["freeze_id"],
            formal_freeze_sha256=
                formal_eod_freeze["freeze_sha256"],
            formal_snapshot_id=
                formal_eod_freeze["snapshot_id"],
            formal_snapshot_sha256=
                formal_eod_freeze["snapshot_sha256"],
            prior_source_horizon=source_horizon_stamp,
            required_boot_actions=required_boot_actions,
            carry_forward=carry_forward,
            open_cross_day_branches=
                open_cross_day_branches,
            unresolved_items=unresolved_items,
            heads=heads,
            opening_instruction=opening_instruction,
        )
        checkpoint_sha256 = hashlib.sha256(
            _json(core).encode("utf-8")
        ).hexdigest()
        created_at = now()
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_next_day_boot_checkpoints(
                    checkpoint_id,relation_id,local_date,
                    prior_formal_eod_close_id,
                    prior_formal_eod_close_date,
                    formal_freeze_id,formal_freeze_sha256,
                    formal_snapshot_id,formal_snapshot_sha256,
                    prior_source_horizon_json,
                    required_boot_actions_json,carry_forward_json,
                    open_cross_day_branches_json,
                    unresolved_items_json,heads_json,
                    opening_instruction,status,checkpoint_sha256,
                    consumed_run_id,consumed_boot_receipt_id,
                    consumed_at,boot_result_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,NULL,NULL,?)
                """,
                (
                    checkpoint_id,
                    relation_id,
                    next_date,
                    formal_eod_freeze["close_id"],
                    close_date,
                    formal_eod_freeze["freeze_id"],
                    formal_eod_freeze["freeze_sha256"],
                    formal_eod_freeze["snapshot_id"],
                    formal_eod_freeze["snapshot_sha256"],
                    _json(source_horizon_stamp),
                    _json(required_boot_actions),
                    _json(carry_forward),
                    _json(open_cross_day_branches),
                    _json(unresolved_items),
                    _json(heads),
                    opening_instruction,
                    "READY",
                    checkpoint_sha256,
                    created_at,
                ),
            )
            c.execute(
                """
                UPDATE relational_day_checkpoints
                SET status='READY'
                WHERE checkpoint_id=? AND relation_id=?
                """,
                (checkpoint_id, relation_id),
            )
            self.store._audit(
                c,
                relation_id,
                "NEXT_DAY_BOOT_CHECKPOINT_READY",
                "next_day_boot_checkpoint",
                checkpoint_id,
                actor=actor,
                payload={
                    "local_date": next_date,
                    "prior_formal_eod_close_id":
                        formal_eod_freeze["close_id"],
                    "open_cross_day_branch_count":
                        len(open_cross_day_branches),
                    "silent_prior_day_rewrite_allowed":
                        False,
                },
            )
        item = {
            **core,
            "checkpoint_sha256": checkpoint_sha256,
            "consumed_run_id": None,
            "consumed_boot_receipt_id": None,
            "consumed_at": None,
            "boot_result": None,
            "created_at": created_at,
            "deduplicated": False,
        }
        verified = self.verify_next_day_boot_checkpoint(
            relation_id=relation_id,
            local_date=next_date,
        )
        if not verified["ok"]:
            raise RuntimeError(
                NEXT_DAY_BOOT_CHECKPOINT_ERROR
                + ": checkpoint durable readback failed"
            )
        return item

    def verify_next_day_boot_checkpoint(
        self,
        *,
        relation_id: str,
        local_date: str,
    ) -> dict[str, Any]:
        checkpoint = self._read_next_day_checkpoint(
            relation_id, local_date
        )
        if checkpoint is None:
            return {
                "ok": False,
                "schema": NEXT_DAY_BOOT_CHECKPOINT_SCHEMA,
                "errors": ["missing_next_day_checkpoint"],
            }
        with self.store.connect() as c:
            freeze = c.execute(
                """
                SELECT * FROM relational_formal_eod_freezes
                WHERE freeze_id=? AND relation_id=?
                """,
                (
                    checkpoint["formal_freeze_id"],
                    relation_id,
                ),
            ).fetchone()
            close_row = c.execute(
                """
                SELECT close_id,close_date,snapshot_id,frozen
                FROM eod_closes
                WHERE close_id=? AND relation_id=?
                """,
                (
                    checkpoint["prior_formal_eod_close_id"],
                    relation_id,
                ),
            ).fetchone()
            legacy = c.execute(
                """
                SELECT checkpoint_id,status,consumed_at
                FROM relational_day_checkpoints
                WHERE checkpoint_id=? AND relation_id=?
                """,
                (checkpoint["checkpoint_id"], relation_id),
            ).fetchone()
        errors: list[str] = []
        core = self._checkpoint_core(
            checkpoint_id=checkpoint["checkpoint_id"],
            relation_id=checkpoint["relation_id"],
            local_date=checkpoint["local_date"],
            prior_formal_eod_close_id=
                checkpoint["prior_formal_eod_close_id"],
            prior_formal_eod_close_date=
                checkpoint["prior_formal_eod_close_date"],
            formal_freeze_id=checkpoint["formal_freeze_id"],
            formal_freeze_sha256=
                checkpoint["formal_freeze_sha256"],
            formal_snapshot_id=
                checkpoint["formal_snapshot_id"],
            formal_snapshot_sha256=
                checkpoint["formal_snapshot_sha256"],
            prior_source_horizon=
                checkpoint["prior_source_horizon"],
            required_boot_actions=
                checkpoint["required_boot_actions"],
            carry_forward=checkpoint["carry_forward"],
            open_cross_day_branches=
                checkpoint["open_cross_day_branches"],
            unresolved_items=checkpoint["unresolved_items"],
            heads=checkpoint["heads"],
            opening_instruction=
                checkpoint["opening_instruction"],
        )
        expected_hash = hashlib.sha256(
            _json(core).encode("utf-8")
        ).hexdigest()
        if checkpoint["checkpoint_sha256"] != expected_hash:
            errors.append("checkpoint_hash_mismatch")
        if checkpoint["status"] not in {
            "READY",
            "CONSUMED_PASS",
        }:
            errors.append("checkpoint_not_boot_usable")
        if (
            freeze is None
            or str(freeze["status"]) != "FROZEN"
            or str(freeze["freeze_sha256"])
            != checkpoint["formal_freeze_sha256"]
            or str(freeze["snapshot_id"])
            != checkpoint["formal_snapshot_id"]
            or str(freeze["snapshot_sha256"])
            != checkpoint["formal_snapshot_sha256"]
        ):
            errors.append("formal_freeze_mismatch")
        if (
            close_row is None
            or str(close_row["close_date"])
            != checkpoint["prior_formal_eod_close_date"]
            or str(close_row["snapshot_id"])
            != checkpoint["formal_snapshot_id"]
            or not bool(close_row["frozen"])
        ):
            errors.append("prior_formal_close_mismatch")
        if not (
            checkpoint["prior_formal_eod_close_date"]
            < checkpoint["local_date"]
        ):
            errors.append("checkpoint_date_not_after_close")
        carry = checkpoint["carry_forward"] or {}
        if (
            carry.get("prior_day_observations_copied")
            is not False
            or carry.get("frozen_prior_day_reopened")
            is not False
            or carry.get(
                "late_prior_day_noncontact_invented"
            )
            is not False
        ):
            errors.append("carry_forward_policy_mismatch")

        governed_checkpoint_branches = [
            item
            for item in (
                checkpoint.get("open_cross_day_branches") or []
            )
            if isinstance(item, dict)
            and item.get("governed_branch_store") is True
            and bool(item.get("branch_fingerprint"))
        ]
        if governed_checkpoint_branches:
            with self.store.connect() as c:
                for item in governed_checkpoint_branches:
                    durable_branch = c.execute(
                        """
                        SELECT branch_id,source_event_id,
                               branch_fingerprint
                        FROM relational_pending_branches
                        WHERE relation_id=? AND branch_id=?
                        """,
                        (
                            relation_id,
                            str(item.get("branch_id") or ""),
                        ),
                    ).fetchone()
                    if durable_branch is None:
                        errors.append(
                            "cross_day_branch_store_missing"
                        )
                        continue
                    if (
                        str(durable_branch["branch_fingerprint"])
                        != str(item.get("branch_fingerprint") or "")
                    ):
                        errors.append(
                            "cross_day_branch_fingerprint_mismatch"
                        )
                    if (
                        str(durable_branch["source_event_id"])
                        != str(item.get("source_event_id") or "")
                    ):
                        errors.append(
                            "cross_day_branch_source_mismatch"
                        )

        if legacy is None:
            errors.append("legacy_checkpoint_marker_missing")
        elif checkpoint["status"] == "READY" and str(
            legacy["status"]
        ) != "READY":
            errors.append("legacy_checkpoint_marker_mismatch")
        elif checkpoint["status"] == "CONSUMED_PASS" and str(
            legacy["status"]
        ) != "CONSUMED_PASS":
            errors.append("legacy_checkpoint_consumption_mismatch")
        return {
            "ok": not errors,
            "schema": NEXT_DAY_BOOT_CHECKPOINT_SCHEMA,
            "owner": "CheckpointBuilder",
            "checkpoint_id": checkpoint["checkpoint_id"],
            "status": checkpoint["status"],
            "checkpoint_sha256":
                checkpoint["checkpoint_sha256"],
            "errors": errors,
        }

    def _read_record(self, relation_id: str, close_date: str) -> dict[str, Any] | None:
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_eod_records
                WHERE relation_id=? AND close_date=?
                """,
                (relation_id, close_date),
            ).fetchone()
        return self._record(row) if row is not None else None

    @staticmethod
    def _record(row) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "feature_outputs_json",
            "growth_state_json",
            "weekly_goal_state_json",
            "dc_obs10_json",
            "live_calibration_overlay_json",
            "temporal_learning_updates_json",
            "forecast_scoring_json",
            "floor_ratchet_decisions_json",
            "frontier_updates_json",
            "calibration_candidates_json",
            "unresolved_items_json",
            "open_cross_day_branches_json",
            "formal_eod_head_promotion_json",
            "next_day_boot_checkpoint_json",
            "writeback_verification_json",
        ):
            item[key[:-5]] = _decode(item.pop(key), {})
        return item

    @staticmethod
    def _migration_close(row: Any) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "formal_head_promotion_json",
            "next_day_boot_checkpoint_json",
            "writeback_verification_json",
            "historical_summary_json",
            "metadata_json",
        ):
            item[key[:-5]] = _decode(item.pop(key), {})
        return item

    def import_migration_close(
        self,
        *,
        relation_id: str,
        source_ref: str,
        source_revision_id: str,
        source_schema: str,
        legacy_close_id: str,
        close_date: str,
        closed_at: str | None,
        source_horizon: str,
        timeline_horizon: str,
        commit_horizons: dict[str, Any],
        runtime_state_commit_status: str,
        formal_head_promotion: dict[str, Any],
        next_day_boot_checkpoint: dict[str, Any],
        writeback_verification: dict[str, Any],
        final_close_receipt_ref: str,
        historical_summary: dict[str, Any],
        metadata: dict[str, Any] | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        required = {
            "source_ref": source_ref,
            "source_revision_id": source_revision_id,
            "source_schema": source_schema,
            "legacy_close_id": legacy_close_id,
            "close_date": close_date,
            "source_horizon": source_horizon,
            "timeline_horizon": timeline_horizon,
            "final_close_receipt_ref": final_close_receipt_ref,
        }
        if any(not str(value or "").strip() for value in required.values()):
            raise ValueError("migration EOD close identity/horizons are required")
        if len(str(source_revision_id).strip()) != 64:
            raise ValueError("migration EOD source revision must be SHA-256")
        for name, value in (
            ("commit_horizons", commit_horizons),
            ("formal_head_promotion", formal_head_promotion),
            ("next_day_boot_checkpoint", next_day_boot_checkpoint),
            ("writeback_verification", writeback_verification),
            ("historical_summary", historical_summary),
        ):
            if not isinstance(value, dict):
                raise ValueError(f"migration EOD {name} must be an object")
        next_day = str(next_day_boot_checkpoint.get("date") or "").strip()
        next_status = str(
            next_day_boot_checkpoint.get("status") or ""
        ).strip().upper()
        if not next_day or next_status not in {
            "PREPARED",
            "READY",
            "PASS_VERIFIED",
        }:
            raise ValueError("migration EOD next-day checkpoint is not usable")

        with self.store.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM relational_migration_eod_closes
                WHERE relation_id=? AND legacy_close_id=?
                """,
                (relation_id, str(legacy_close_id).strip()),
            ).fetchone()
            if existing is not None:
                if (
                    str(existing["source_ref"]) != str(source_ref)
                    or str(existing["source_revision_id"])
                    != str(source_revision_id).strip().lower()
                ):
                    raise ValueError(
                        "migration EOD close conflicts with an already imported "
                        "source revision"
                    )
                item = self._migration_close(existing)
                checkpoint = c.execute(
                    """
                    SELECT * FROM relational_migration_day_checkpoints
                    WHERE relation_id=? AND migration_close_id=?
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (relation_id, item["migration_close_id"]),
                ).fetchone()
                item["next_day_checkpoint"] = (
                    dict(checkpoint) if checkpoint is not None else {}
                )
                item["deduplicated"] = True
                return item

            migration_close_id = "rel-migration-eod-" + uuid.uuid4().hex
            checkpoint_id = (
                "rel-migration-day-checkpoint-" + uuid.uuid4().hex
            )
            created_at = now()
            c.execute(
                """
                INSERT INTO relational_migration_eod_closes(
                    migration_close_id,relation_id,source_ref,
                    source_revision_id,source_schema,legacy_close_id,
                    close_date,closed_at,source_horizon,timeline_horizon,
                    event_ledger_commit_horizon,timeline_index_commit_horizon,
                    temporal_learning_commit_horizon,
                    runtime_state_commit_status,formal_head_promotion_json,
                    next_day_boot_checkpoint_json,writeback_verification_json,
                    final_close_receipt_ref,historical_summary_json,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    migration_close_id,
                    relation_id,
                    str(source_ref).strip()[:1600],
                    str(source_revision_id).strip().lower(),
                    str(source_schema).strip()[:180],
                    str(legacy_close_id).strip()[:500],
                    str(close_date).strip()[:40],
                    str(closed_at or "").strip()[:200] or None,
                    str(source_horizon).strip()[:200],
                    str(timeline_horizon).strip()[:200],
                    str(commit_horizons.get("event_ledger") or "")[:200],
                    str(commit_horizons.get("timeline_index") or "")[:200],
                    str(commit_horizons.get("temporal_learning") or "")[:200],
                    str(runtime_state_commit_status or "")[:200],
                    _json(formal_head_promotion),
                    _json(next_day_boot_checkpoint),
                    _json(writeback_verification),
                    str(final_close_receipt_ref).strip()[:1000],
                    _json(historical_summary),
                    _json(metadata or {}),
                    created_at,
                ),
            )
            c.execute(
                """
                INSERT INTO relational_migration_day_checkpoints(
                    checkpoint_id,relation_id,migration_close_id,local_date,
                    prior_legacy_close_id,status,source_ref,created_at
                ) VALUES(?,?,?,?,?,?,?,?)
                """,
                (
                    checkpoint_id,
                    relation_id,
                    migration_close_id,
                    next_day[:40],
                    str(legacy_close_id).strip()[:500],
                    "PREPARED_MIGRATED_REFERENCE",
                    str(source_ref).strip()[:1600],
                    created_at,
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "MIGRATION_EOD_CLOSE_IMPORTED",
                "migration_eod_close",
                migration_close_id,
                actor=actor,
                payload={
                    "legacy_close_id": legacy_close_id,
                    "close_date": close_date,
                    "next_day": next_day,
                    "writeback_verified": bool(
                        writeback_verification.get("verified")
                    ),
                    "formal_wall_promoted": False,
                    "native_eod_close_created": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_migration_eod_closes
                WHERE migration_close_id=?
                """,
                (migration_close_id,),
            ).fetchone()
            checkpoint = c.execute(
                """
                SELECT * FROM relational_migration_day_checkpoints
                WHERE checkpoint_id=?
                """,
                (checkpoint_id,),
            ).fetchone()
        item = self._migration_close(row)
        item["next_day_checkpoint"] = dict(checkpoint)
        item["deduplicated"] = False
        return item

    def close_day(
        self,
        *,
        relation_id: str,
        close_date: str,
        snapshot_id: str,
        source_horizon: str,
        summary: str,
        weekly_goal_state: dict[str, Any],
        feature_outputs: dict[str, Any],
        dc_obs10: Any,
        live_calibration_overlay: dict[str, Any],
        floor_ratchet_decisions: list[dict[str, Any]],
        frontier_updates: list[dict[str, Any]],
        calibration_candidates: list[dict[str, Any]],
        unresolved_items: list[str],
        open_cross_day_branches: list[dict[str, Any]],
        actor: str = "owner",
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        existing = self._read_record(relation_id, close_date)
        if existing is not None:
            with self.store.connect() as c:
                primitive = c.execute(
                    """
                    SELECT snapshot_id,source_horizon
                    FROM eod_closes
                    WHERE relation_id=? AND close_date=?
                    """,
                    (relation_id, close_date),
                ).fetchone()
            if (
                primitive is None
                or str(primitive["snapshot_id"]) != str(snapshot_id)
                or str(primitive["source_horizon"])
                != str(source_horizon)
            ):
                raise ValueError(
                    "formal EOD freeze is immutable; conflicting "
                    "same-day reclose is forbidden"
                )
            freeze = self._read_formal_freeze(
                relation_id, close_date
            )
            if freeze is None:
                raise RuntimeError(
                    FORMAL_EOD_FREEZE_ERROR
                    + ": formal close is missing freeze receipt"
                )
            verification = self.verify_formal_freeze(
                relation_id=relation_id,
                close_date=close_date,
            )
            if not verification["ok"]:
                raise RuntimeError(
                    FORMAL_EOD_FREEZE_ERROR
                    + ": existing formal freeze failed verification"
                )
            checkpoint_date = self._next_date(close_date)
            checkpoint = self._read_next_day_checkpoint(
                relation_id, checkpoint_date
            )
            checkpoint_verification = (
                self.verify_next_day_boot_checkpoint(
                    relation_id=relation_id,
                    local_date=checkpoint_date,
                )
                if checkpoint is not None
                else {
                    "ok": False,
                    "errors": ["missing_next_day_checkpoint"],
                }
            )
            if not checkpoint_verification["ok"]:
                raise RuntimeError(
                    NEXT_DAY_BOOT_CHECKPOINT_ERROR
                    + ": existing formal close lacks verified checkpoint"
                )
            existing["formal_eod_freeze"] = freeze
            existing["formal_eod_freeze_verification"] = (
                verification
            )
            existing["next_day_boot_checkpoint"] = checkpoint
            existing[
                "next_day_boot_checkpoint_verification"
            ] = checkpoint_verification
            carries = self.runtime.list_cross_day_branch_carries(
                relation_id,
                close_id=str(existing["close_id"]),
                limit=5000,
            )
            existing["cross_day_branch_persistence"] = {
                "schema":
                    "MSC-RELATIONAL-CROSS-DAY-BRANCH-1.0",
                "owner": "TemporalEngine/BranchManager",
                "status": "PASS",
                "carry_count": len(carries),
                "branch_ids": sorted(
                    str(item.get("branch_id") or "")
                    for item in carries
                ),
                "carries": carries,
                "verified": True,
                "branch_resolution_performed": False,
                "formal_eod_rewritten": False,
            }
            existing["deduplicated"] = True
            return existing

        expected_features = set(FEATURE_REGISTRY)
        actual_features = set(feature_outputs or {})
        if actual_features != expected_features:
            missing = sorted(expected_features - actual_features)
            extra = sorted(actual_features - expected_features)
            raise ValueError(
                f"EOD feature output mismatch; missing={missing}, extra={extra}"
            )
        if not isinstance(weekly_goal_state, dict):
            raise ValueError("weekly_goal_state must be explicit")
        for name, value in (
            ("floor_ratchet_decisions", floor_ratchet_decisions),
            ("frontier_updates", frontier_updates),
            ("calibration_candidates", calibration_candidates),
            ("unresolved_items", unresolved_items),
            ("open_cross_day_branches", open_cross_day_branches),
        ):
            if not isinstance(value, list):
                raise ValueError(f"{name} must be a list")

        head, run = self._runtime_head(relation_id)
        if str(run["status"]) != "PASS":
            raise ValueError("formal EOD requires a PASS runtime run")
        if str(run["local_date"]) != str(close_date):
            raise ValueError("formal EOD close date must match runtime local date")
        verification = self.runtime.verify_consistency(
            relation_id,
            run_id=str(run["run_id"]),
        )
        run_metadata = _decode(run.get("metadata_json"), {})
        source_horizon_stamp = run_metadata.get("source_horizon")
        if (
            not isinstance(source_horizon_stamp, dict)
            or source_horizon_stamp.get("schema")
            != "MSC-SOURCE-HORIZON-1.0"
            or int(
                source_horizon_stamp.get("through_ingest_sequence")
                or 0
            )
            != int(run["source_horizon_sequence"])
        ):
            raise RuntimeError(
                "formal EOD requires a verified runtime source-horizon stamp"
            )
        verification = dict(verification)
        verification["source_horizon"] = source_horizon_stamp
        if not verification["ok"]:
            raise RuntimeError(
                "formal EOD blocked by runtime writeback verification: "
                + ",".join(verification["errors"])
            )

        with self.store.connect() as c:
            latest_event = c.execute(
                """
                SELECT MAX(ingest_sequence) AS horizon
                FROM evidence_events
                WHERE relation_id=? AND runtime_eligible=1
                """,
                (relation_id,),
            ).fetchone()
        event_horizon = int(latest_event["horizon"] or 0)
        if int(run["source_horizon_sequence"]) < event_horizon:
            raise ValueError(
                "formal EOD runtime source horizon is behind the event ledger"
            )

        branch_snapshot = (
            self.runtime.cross_day_branch_snapshot_for_close(
                relation_id=relation_id,
                close_date=close_date,
                knowledge_cutoff=source_horizon,
                source_horizon_sequence=event_horizon,
            )
        )
        managed_branches = list(
            branch_snapshot.get("branches") or []
        )
        managed_ids = {
            str(item.get("branch_id") or "")
            for item in managed_branches
            if isinstance(item, dict)
        }
        compatibility_branches: list[dict[str, Any]] = []
        for item in open_cross_day_branches:
            if not isinstance(item, dict):
                raise ValueError(
                    "open_cross_day_branches entries must be objects"
                )
            branch_id = str(item.get("branch_id") or "").strip()
            if branch_id and branch_id in managed_ids:
                continue
            compatibility = dict(item)
            compatibility.setdefault(
                "governed_branch_store",
                False,
            )
            compatibility.setdefault(
                "branch_resolution_performed",
                False,
            )
            compatibility.setdefault(
                "pending_is_negative_evidence",
                False,
            )
            compatibility_branches.append(compatibility)
        canonical_open_cross_day_branches = (
            managed_branches + compatibility_branches
        )

        temporal_horizon = self._temporal_horizon(relation_id)
        temporal_updates = self.runtime.temporal_model(relation_id)
        forecast_scoring = self._forecast_scoring(relation_id)
        growth_state = (
            self.growth.state(relation_id, limit=500)
            if self.growth is not None
            else {
                "ok": False,
                "status": "UNKNOWN",
                "reason": "growth engine unavailable",
            }
        )
        calibration_state = (
            self.calibration.current_profile(relation_id)
            if self.calibration is not None
            else None
        )
        overlay = dict(live_calibration_overlay or {})
        if self.overlay is not None:
            persisted_overlay = self.overlay.state(relation_id, limit=500)
            overlay.setdefault("persisted_overlay", persisted_overlay)
        overlay.setdefault("promoted_profile", calibration_state)
        overlay["simulation_output_promotes_wall"] = False
        overlay["operational_wall_equals_calibration_overlay"] = False

        primitive_close = self.store.close_eod(
            relation_id=relation_id,
            close_date=close_date,
            snapshot_id=snapshot_id,
            source_horizon=source_horizon,
            summary=summary,
            actor=actor,
        )
        close_id = primitive_close["close_id"]
        next_date = self._next_date(close_date)
        checkpoint_id = "rel-checkpoint-" + uuid.uuid4().hex
        final_receipt = "rel-eod-receipt-" + uuid.uuid4().hex
        promotion = {
            "status": "PASS_VERIFIED",
            "close_id": close_id,
            "snapshot_id": snapshot_id,
            "source_horizon": source_horizon_stamp,
        }
        checkpoint = {
            "checkpoint_id": checkpoint_id,
            "date": next_date,
            "status": "PREPARED",
            "prior_formal_eod_close_id": close_id,
            "prior_source_horizon": source_horizon_stamp,
        }

        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_day_checkpoints VALUES(?,?,?,?,?,NULL,?)
                """,
                (
                    checkpoint_id,
                    relation_id,
                    next_date,
                    close_id,
                    "PREPARED",
                    now(),
                ),
            )
            c.execute(
                """
                UPDATE relational_runtime_heads
                SET prior_formal_eod_close_id=formal_eod_close_id,
                    formal_eod_close_id=?,status='FORMAL_EOD_CLOSED',
                    updated_at=?
                WHERE relation_id=?
                """,
                (close_id, now(), relation_id),
            )
            eod_record_id = "rel-eod-record-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO relational_eod_records VALUES(
                    ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                )
                """,
                (
                    eod_record_id,
                    relation_id,
                    close_date,
                    close_id,
                    run["run_id"],
                    event_horizon,
                    event_horizon,
                    temporal_horizon,
                    _json(feature_outputs),
                    _json(growth_state),
                    _json(weekly_goal_state),
                    _json(dc_obs10),
                    _json(overlay),
                    _json(temporal_updates),
                    _json(forecast_scoring),
                    _json(floor_ratchet_decisions),
                    _json(frontier_updates),
                    _json(calibration_candidates),
                    _json(unresolved_items),
                    _json(canonical_open_cross_day_branches),
                    "PASS_VERIFIED",
                    _json(promotion),
                    _json(checkpoint),
                    _json(verification),
                    final_receipt,
                    "PASS",
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "FORMAL_EOD_CLOSED",
                "eod_record",
                eod_record_id,
                actor=actor,
                payload={
                    "close_date": close_date,
                    "close_id": close_id,
                    "final_close_receipt": final_receipt,
                    "next_day_checkpoint": checkpoint_id,
                },
            )

        formal_eod_freeze = self._write_formal_freeze(
            relation_id=relation_id,
            close_date=close_date,
            close_id=close_id,
            snapshot_id=snapshot_id,
            runtime_run_id=str(run["run_id"]),
            source_horizon_sequence=int(event_horizon),
            source_horizon=source_horizon_stamp,
            actor=actor,
        )

        next_day_checkpoint = (
            self._build_next_day_boot_checkpoint(
                checkpoint_id=checkpoint_id,
                relation_id=relation_id,
                close_date=close_date,
                next_date=next_date,
                formal_eod_freeze=formal_eod_freeze,
                source_horizon_stamp=source_horizon_stamp,
                run_metadata=run_metadata,
                weekly_goal_state=weekly_goal_state,
                calibration_candidates=calibration_candidates,
                unresolved_items=unresolved_items,
                open_cross_day_branches=
                    canonical_open_cross_day_branches,
                actor=actor,
            )
        )
        next_day_checkpoint_verification = (
            self.verify_next_day_boot_checkpoint(
                relation_id=relation_id,
                local_date=next_date,
            )
        )
        if not next_day_checkpoint_verification["ok"]:
            raise RuntimeError(
                NEXT_DAY_BOOT_CHECKPOINT_ERROR
                + ": next-day checkpoint verification failed"
            )

        cross_day_branch_persistence = (
            self.runtime.persist_cross_day_branch_carries(
                relation_id=relation_id,
                branch_snapshot=branch_snapshot,
                close_date=close_date,
                close_id=close_id,
                carried_to_date=next_date,
                checkpoint_id=checkpoint_id,
                actor=actor,
            )
        )
        if not cross_day_branch_persistence.get("verified"):
            raise RuntimeError(
                "cross-day branch persistence readback failed"
            )
        checkpoint_managed_ids = {
            str(item.get("branch_id") or "")
            for item in (
                next_day_checkpoint.get(
                    "open_cross_day_branches"
                ) or []
            )
            if isinstance(item, dict)
            and item.get("governed_branch_store") is True
            and bool(item.get("branch_fingerprint"))
        }
        if checkpoint_managed_ids != managed_ids:
            raise RuntimeError(
                "cross-day branch checkpoint mismatch"
            )

        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_eod_records
                SET next_day_boot_checkpoint_json=?
                WHERE relation_id=? AND close_date=?
                """,
                (
                    _json(next_day_checkpoint),
                    relation_id,
                    close_date,
                ),
            )

        record = self._read_record(relation_id, close_date)
        if record is None:
            raise RuntimeError("EOD readback failed")
        with self.store.connect() as c:
            head_readback = c.execute(
                """
                SELECT formal_eod_close_id,status
                FROM relational_runtime_heads WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
            checkpoint_readback = c.execute(
                """
                SELECT * FROM relational_day_checkpoints
                WHERE checkpoint_id=?
                """,
                (checkpoint_id,),
            ).fetchone()
        freeze_verification = self.verify_formal_freeze(
            relation_id=relation_id,
            close_date=close_date,
        )
        readback_ok = (
            freeze_verification["ok"]
            and next_day_checkpoint_verification["ok"]
            and bool(cross_day_branch_persistence.get("verified"))
            and next_day_checkpoint["status"] == "READY"
            and head_readback is not None
            and head_readback["formal_eod_close_id"] == close_id
            and head_readback["status"] == "FORMAL_EOD_CLOSED"
            and checkpoint_readback is not None
            and checkpoint_readback["prior_formal_eod_close_id"] == close_id
            and record["final_close_receipt"] == final_receipt
        )
        if not readback_ok:
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_eod_records
                    SET status='FAIL'
                    WHERE relation_id=? AND close_date=?
                    """,
                    (relation_id, close_date),
                )
            raise RuntimeError("EOD writeback readback verification failed")

        record["deduplicated"] = False
        record["source_horizon_stamp"] = source_horizon_stamp
        record["formal_eod_freeze"] = formal_eod_freeze
        record["formal_eod_freeze_verification"] = (
            freeze_verification
        )
        record["next_day_boot_checkpoint"] = (
            next_day_checkpoint
        )
        record[
            "next_day_boot_checkpoint_verification"
        ] = next_day_checkpoint_verification
        record["cross_day_branch_snapshot"] = branch_snapshot
        record["cross_day_branch_persistence"] = (
            cross_day_branch_persistence
        )
        record["close_rules"] = {
            "formal_head_promoted": True,
            "feature_state_committed": True,
            "temporal_learning_committed": True,
            "open_cross_day_branches_preserved": True,
            "governed_cross_day_branch_store": True,
            "governed_open_branch_count":
                int(branch_snapshot.get("branch_count") or 0),
            "compatibility_open_branch_count":
                len(compatibility_branches),
            "branch_resolution_performed": False,
            "pending_branch_is_negative_evidence": False,
            "next_day_checkpoint_prepared": True,
            "next_day_checkpoint_ready": True,
            "next_day_checkpoint_hash_verified": True,
            "every_write_readback_verified": True,
            "close_can_pass_with_failed_writeback": False,
            "simulation_output_promotes_wall": False,
            "source_horizon_stamped": True,
            "formal_close_frozen": True,
            "formal_close_immutable": True,
            "later_same_day_evidence_addendum_only": True,
            "silent_same_day_rewrite_allowed": False,
            "next_day_checkpoint_owned_by_transaction_67": False,
            "next_day_checkpoint_owner": "CheckpointBuilder",
            "next_day_checkpoint_consumed_by_runtime_boot": True,
            "late_evidence_addendum_owned_by_transaction_68": True,
        }
        return record

    def state(self, relation_id: str, *, limit: int = 30) -> dict[str, Any]:
        with self.store.connect() as c:
            records = c.execute(
                """
                SELECT * FROM relational_eod_records
                WHERE relation_id=? ORDER BY close_date DESC LIMIT ?
                """,
                (relation_id, max(1, min(100, int(limit)))),
            ).fetchall()
            freezes = c.execute(
                """
                SELECT * FROM relational_formal_eod_freezes
                WHERE relation_id=? ORDER BY close_date DESC LIMIT ?
                """,
                (relation_id, max(1, min(100, int(limit)))),
            ).fetchall()
            next_day_checkpoints = c.execute(
                """
                SELECT * FROM relational_next_day_boot_checkpoints
                WHERE relation_id=? ORDER BY local_date DESC LIMIT ?
                """,
                (relation_id, max(1, min(100, int(limit)))),
            ).fetchall()
            checkpoints = c.execute(
                """
                SELECT * FROM relational_day_checkpoints
                WHERE relation_id=? ORDER BY local_date DESC LIMIT ?
                """,
                (relation_id, max(1, min(100, int(limit)))),
            ).fetchall()
            migration_records = c.execute(
                """
                SELECT * FROM relational_migration_eod_closes
                WHERE relation_id=? ORDER BY close_date DESC,created_at DESC
                LIMIT ?
                """,
                (relation_id, max(1, min(100, int(limit)))),
            ).fetchall()
            migration_checkpoints = c.execute(
                """
                SELECT * FROM relational_migration_day_checkpoints
                WHERE relation_id=? ORDER BY local_date DESC,created_at DESC
                LIMIT ?
                """,
                (relation_id, max(1, min(100, int(limit)))),
            ).fetchall()
        return {
            "ok": True,
            "schema": "MSC-RELATIONAL-EOD-1.4",
            "relation_id": relation_id,
            "closes": [self._record(row) for row in records],
            "formal_freezes": [
                {
                    **{
                        k: v
                        for k, v in dict(row).items()
                        if k not in {
                            "source_horizon_json",
                            "metadata_json",
                        }
                    },
                    "source_horizon": _decode(
                        row["source_horizon_json"], {}
                    ),
                    "metadata": _decode(
                        row["metadata_json"], {}
                    ),
                }
                for row in freezes
            ],
            "next_day_boot_checkpoints": [
                self._checkpoint_item(row)
                for row in next_day_checkpoints
            ],
            "checkpoints": [dict(row) for row in checkpoints],
            "migration_closes": [
                self._migration_close(row) for row in migration_records
            ],
            "migration_checkpoints": [
                dict(row) for row in migration_checkpoints
            ],
        }
