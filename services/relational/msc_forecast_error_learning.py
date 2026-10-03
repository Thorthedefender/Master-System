"""CAP-193 forecast-error learning for Growth Learning.

CAP-193 converts a verified CAP-192 forecast outcome score into an owner-review
Learning Fabric candidate. It preserves the scored error and frozen prediction
context without inventing error, changing model weights, changing calibration,
or mutating live relational state. Training/promotion remains owner-gated.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any

from services.relational.msc_forecast_outcome_scoring import (
    ForecastOutcomeScoringEngine,
)


SCHEMA = "MSC-FORECAST-ERROR-LEARNING-1.0"
ERROR = "MSC-FORECAST-ERROR-LEARNING-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"
LEARNING_READY_RESOLUTIONS = {"PARTIAL", "HIT", "MISS"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


class ForecastErrorLearningEngine:
    """Project verified CAP-192 scoring error into owner-gated Learning."""

    def __init__(self, store: Any, *, learning_store: Any) -> None:
        self.store = store
        self.learning_store = learning_store
        self.scoring = ForecastOutcomeScoringEngine(store)
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS forecast_error_learning_receipts (
                    learning_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    score_id TEXT NOT NULL UNIQUE,
                    prediction_entry_id TEXT NOT NULL,
                    prediction_code TEXT NOT NULL,
                    resolution_class TEXT NOT NULL,
                    error_score REAL,
                    learning_status TEXT NOT NULL,
                    learning_source_id TEXT,
                    learning_observation_id TEXT,
                    learning_manifest_json TEXT NOT NULL,
                    learning_manifest_sha256 TEXT NOT NULL,
                    learning_fingerprint TEXT NOT NULL UNIQUE,
                    owner_review_required INTEGER NOT NULL,
                    automatic_model_update INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(score_id)
                        REFERENCES forecast_outcome_scores(score_id),
                    FOREIGN KEY(prediction_entry_id)
                        REFERENCES prediction_register_entries(entry_id)
                );
                CREATE INDEX IF NOT EXISTS idx_forecast_error_learning_scope
                    ON forecast_error_learning_receipts(
                        relation_id,created_at DESC,score_id
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-193",
            "audit_unit": "LT-AUDIT-MIG-193",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": ["C11"],
            "owner": "Growth Learning/Forecast Learning",
            "work_type": "LEARNING LOOP",
            "migration_destination": "MSC Growth Learning",
            "input_contract": "VERIFIED_CAP192_FORECAST_ERROR",
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "learning_candidate_requires_owner_review": True,
            "automatic_training_allowed": False,
            "automatic_model_update_allowed": False,
            "automatic_calibration_update_allowed": False,
            "missing_error_score_is_invented": False,
            "unresolved_outcome_is_learned": False,
            "cap_194_type_separation_implemented_here": False,
            "cap_195_simulation_firewall_implemented_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _authority() -> dict[str, Any]:
        return {
            "learning_output_is_source_evidence": False,
            "learning_output_moves_formal_state": False,
            "learning_output_mutates_source_state": False,
            "learning_output_mutates_live_state": False,
            "learning_output_mutates_counterpart_state": False,
            "learning_output_mutates_relationship_state": False,
            "learning_output_mutates_relationship_wall": False,
            "learning_output_mutates_gates": False,
            "learning_output_mutates_consent": False,
            "learning_output_mutates_calibration": False,
            "learning_output_updates_model_weights": False,
            "learning_output_executes_behavior": False,
            "training_candidate_created_automatically": False,
            "downstream_presentation_can_redefine_learning_receipt": False,
        }

    def _score(self, score_id: str) -> dict[str, Any]:
        score_id = self._clean(score_id, 300)
        if not score_id:
            raise ValueError(ERROR + ": score_id is required")
        verification = self.scoring.verify_score(score_id)
        if not verification["ok"]:
            raise RuntimeError(
                ERROR + ": CAP-192 score failed readback verification"
            )
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM forecast_outcome_scores
                WHERE score_id=?
                """,
                (score_id,),
            ).fetchone()
        if row is None:
            raise KeyError(score_id)
        item = dict(row)
        item["evidence_event_ids"] = json.loads(
            item.pop("evidence_event_ids_json")
        )
        item["hit_criteria"] = json.loads(
            item.pop("hit_criteria_json")
        )
        item["miss_criteria"] = json.loads(
            item.pop("miss_criteria_json")
        )
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        return item

    @staticmethod
    def _learning_status(score: dict[str, Any]) -> str:
        if score["resolution_class"] not in LEARNING_READY_RESOLUTIONS:
            return "DEFERRED_UNRESOLVED"
        if score["error_score"] is None:
            return "DEFERRED_NO_ERROR_SCORE"
        return "PENDING_OWNER_REVIEW"

    def _item(self, row: Any) -> dict[str, Any]:
        item = dict(row)
        item["learning_manifest"] = json.loads(
            item.pop("learning_manifest_json")
        )
        item["owner_review_required"] = bool(
            item["owner_review_required"]
        )
        item["automatic_model_update"] = bool(
            item["automatic_model_update"]
        )
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Forecast Learning"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["authority"] = self._authority()
        item["metadata"] = self._metadata()
        item["learning_candidate_created"] = bool(
            item["learning_observation_id"]
        )
        item["training_candidate_created"] = False
        item["calibration_updated"] = False
        item["model_weights_updated"] = False
        item["formal_state_mutated"] = False
        item["live_state_mutated"] = False
        item["automatic_behavior_executed"] = False
        return item

    def learn(
        self,
        *,
        score_id: str,
        actor_person_id: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        score = self._score(score_id)
        status = self._learning_status(score)
        note = self._clean(note, 8000)
        score_snapshot = {
            "score_id": score["score_id"],
            "relation_id": score["relation_id"],
            "prediction_entry_id": score["prediction_entry_id"],
            "prediction_code": score["prediction_code"],
            "resolution_class": score["resolution_class"],
            "outcome_summary": score["outcome_summary"],
            "evidence_event_ids": score["evidence_event_ids"],
            "hit_criteria": score["hit_criteria"],
            "miss_criteria": score["miss_criteria"],
            "error_score": score["error_score"],
            "score_source_manifest_sha256": (
                score["source_manifest_sha256"]
            ),
            "score_fingerprint": score["score_fingerprint"],
            "source_manifest": score["source_manifest"],
        }
        learning_manifest = {
            "score": score_snapshot,
            "learning": {
                "status": status,
                "error_score": score["error_score"],
                "resolution_class": score["resolution_class"],
                "note": note,
                "owner_review_required": status == "PENDING_OWNER_REVIEW",
                "automatic_training_allowed": False,
                "automatic_model_update_allowed": False,
                "automatic_calibration_update_allowed": False,
                "missing_error_score_is_invented": False,
                "unresolved_outcome_is_learned": False,
                "source_output_is_source_evidence": False,
            },
            "source_contract": {
                "input": "verified CAP-192 forecast error",
                "preserve_scored_error_exactly": True,
                "owner_review_before_learning_promotion": True,
                "no_automatic_training": True,
                "no_automatic_model_update": True,
                "no_automatic_calibration_update": True,
            },
        }
        manifest_hash = _sha(learning_manifest)
        fingerprint = _sha(
            {
                "learning_manifest_sha256": manifest_hash,
                "metadata": self._metadata(),
            }
        )

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM forecast_error_learning_receipts
                WHERE score_id=?
                """,
                (score["score_id"],),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            if existing["learning_fingerprint"] != fingerprint:
                raise ValueError(
                    ERROR
                    + ": score already has a different frozen learning receipt"
                )
            verification = self.verify_learning(
                existing["learning_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing learning receipt failed readback verification"
                )
            existing["verification"] = verification
            existing["deduplicated"] = True
            return existing

        learning_source_id = None
        learning_observation_id = None
        if status == "PENDING_OWNER_REVIEW":
            source = self.learning_store.register_source(
                source_kind="forecast_error_learning",
                source_ref=score["score_id"],
                modality="forecast_error",
                person_id=actor_person_id,
                authorization_scope="owner",
                metadata={
                    "relation_id": score["relation_id"],
                    "score_id": score["score_id"],
                    "prediction_entry_id": score[
                        "prediction_entry_id"
                    ],
                    "prediction_code": score["prediction_code"],
                    "resolution_class": score["resolution_class"],
                    "error_score": score["error_score"],
                    "model_derived_feedback": True,
                    "source_evidence": False,
                    "owner_review_required": True,
                    "automatic_training": False,
                },
                related_person_ids=(
                    [actor_person_id] if actor_person_id else []
                ),
            )
            observation = (
                self.learning_store.register_candidate_observation(
                    candidate_key=(
                        "forecast-error-learning:" + score["score_id"]
                    ),
                    source_id=source["source_id"],
                    feature_type="forecast_prediction_error",
                    value={
                        "relation_id": score["relation_id"],
                        "score_id": score["score_id"],
                        "prediction_entry_id": score[
                            "prediction_entry_id"
                        ],
                        "prediction_code": score["prediction_code"],
                        "resolution_class": score["resolution_class"],
                        "error_score": score["error_score"],
                        "outcome_summary": score["outcome_summary"],
                        "evidence_event_ids": score[
                            "evidence_event_ids"
                        ],
                        "frozen_prediction": score[
                            "source_manifest"
                        ].get("prediction"),
                        "owner_review_required": True,
                        "automatic_model_update": False,
                        "automatic_calibration_update": False,
                    },
                    confidence=1.0,
                    derivation_type="documented",
                    extractor="forecast-error-learning-cap193",
                )
            )
            learning_source_id = source["source_id"]
            learning_observation_id = observation["observation_id"]

        learning_id = "forecast-error-learning-" + uuid.uuid4().hex
        created_at = datetime.now().astimezone().isoformat()
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO forecast_error_learning_receipts(
                    learning_id,relation_id,score_id,prediction_entry_id,
                    prediction_code,resolution_class,error_score,
                    learning_status,learning_source_id,
                    learning_observation_id,learning_manifest_json,
                    learning_manifest_sha256,learning_fingerprint,
                    owner_review_required,automatic_model_update,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    learning_id,
                    score["relation_id"],
                    score["score_id"],
                    score["prediction_entry_id"],
                    score["prediction_code"],
                    score["resolution_class"],
                    score["error_score"],
                    status,
                    learning_source_id,
                    learning_observation_id,
                    _json(learning_manifest),
                    manifest_hash,
                    fingerprint,
                    1 if status == "PENDING_OWNER_REVIEW" else 0,
                    0,
                    created_at,
                ),
            )
            self.store._audit(
                con,
                score["relation_id"],
                "FORECAST_ERROR_LEARNING_CAP193",
                "forecast_error_learning",
                learning_id,
                actor=actor,
                payload={
                    "score_id": score["score_id"],
                    "prediction_entry_id": score[
                        "prediction_entry_id"
                    ],
                    "resolution_class": score["resolution_class"],
                    "error_score": score["error_score"],
                    "learning_status": status,
                    "learning_observation_id": learning_observation_id,
                    "owner_review_required": (
                        status == "PENDING_OWNER_REVIEW"
                    ),
                    "automatic_model_update": False,
                    "automatic_calibration_update": False,
                    "training_candidate_created": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM forecast_error_learning_receipts
                WHERE learning_id=?
                """,
                (learning_id,),
            ).fetchone()
        item = self._item(row)
        item["deduplicated"] = False
        item["verification"] = self.verify_learning(learning_id)
        return item

    def latest_learning(
        self,
        relation_id: str,
        *,
        score_id: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_learning(
            relation_id,
            score_id=score_id,
            limit=1,
        )
        return items[0] if items else None

    def list_learning(
        self,
        relation_id: str,
        *,
        score_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(500, int(limit)))
        score_id = self._clean(score_id, 300) or None
        sql = """
            SELECT * FROM forecast_error_learning_receipts
            WHERE relation_id=?
        """
        params: list[Any] = [relation_id]
        if score_id is not None:
            sql += " AND score_id=?"
            params.append(score_id)
        sql += " ORDER BY created_at DESC,learning_id DESC LIMIT ?"
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]

    def verify_learning(self, learning_id: str) -> dict[str, Any]:
        learning_id = self._clean(learning_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM forecast_error_learning_receipts
                WHERE learning_id=?
                """,
                (learning_id,),
            ).fetchone()
        if row is None:
            raise KeyError(learning_id)
        item = self._item(row)
        errors: list[str] = []
        manifest = item["learning_manifest"]
        score = manifest.get("score") or {}
        learning = manifest.get("learning") or {}
        checks = {
            "relation_id_mismatch": (
                item["relation_id"],
                score.get("relation_id"),
            ),
            "score_id_mismatch": (
                item["score_id"],
                score.get("score_id"),
            ),
            "prediction_entry_id_mismatch": (
                item["prediction_entry_id"],
                score.get("prediction_entry_id"),
            ),
            "prediction_code_mismatch": (
                item["prediction_code"],
                score.get("prediction_code"),
            ),
            "resolution_class_mismatch": (
                item["resolution_class"],
                score.get("resolution_class"),
            ),
            "error_score_mismatch": (
                item["error_score"],
                score.get("error_score"),
            ),
            "learning_status_mismatch": (
                item["learning_status"],
                learning.get("status"),
            ),
            "owner_review_required_mismatch": (
                item["owner_review_required"],
                learning.get("owner_review_required"),
            ),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)
        expected_hash = _sha(manifest)
        if expected_hash != item["learning_manifest_sha256"]:
            errors.append("learning_manifest_sha256_mismatch")
        expected_fingerprint = _sha(
            {
                "learning_manifest_sha256": expected_hash,
                "metadata": self._metadata(),
            }
        )
        if expected_fingerprint != item["learning_fingerprint"]:
            errors.append("learning_fingerprint_mismatch")
        if item["automatic_model_update"]:
            errors.append("automatic_model_update_forbidden")
        try:
            score_check = self.scoring.verify_score(item["score_id"])
            if not score_check["ok"]:
                errors.append("score_readback_failed")
        except Exception:
            errors.append("score_readback_failed")
        return {
            "ok": not errors,
            "schema": SCHEMA,
            "learning_id": learning_id,
            "errors": errors,
        }
