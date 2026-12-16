"""Preregistered naturalistic Prediction Register for Relational Calibration.

Predictions are frozen against an evidence cutoff. They may define explicit hit
and miss conditions and can be updated with naturalistic evidence only.
Prediction scoring is evidence about model calibration, not permission to probe,
pressure, or manufacture relational behavior.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from services.ingest.msc_source_tier import (
    require_no_stage_match_probability,
    require_no_personal_hypothesis_register_v2,
)

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
    now,
)

RESOLUTION_CLASSES = {"open", "partial", "hit", "miss"}
REGISTER_STATES = {"OPEN", "PARTIAL_SUPPORT", "STRONG_PARTIAL_SUPPORT", "HIT", "MISS", "CLOSED"}


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _decode(raw: str | None, default: Any) -> Any:
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


class RelationalPredictionRegister:
    def __init__(self, store: RelationalCalibrationStore):
        self.store = store
        self._init_tables()

    def _init_tables(self) -> None:
        with self.store.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS relational_predictions (
                    prediction_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    forecast_id TEXT NOT NULL,
                    code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    prediction_text TEXT NOT NULL,
                    evidence_cutoff TEXT NOT NULL,
                    observation_window TEXT,
                    hit_conditions_json TEXT NOT NULL,
                    miss_conditions_json TEXT NOT NULL,
                    naturalistic_only INTEGER NOT NULL,
                    state TEXT NOT NULL,
                    resolution_class TEXT NOT NULL,
                    state_label TEXT NOT NULL,
                    registered_at TEXT NOT NULL,
                    closed_at TEXT,
                    source_ref TEXT,
                    UNIQUE(relation_id,code)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_prediction_state
                    ON relational_predictions(relation_id,state,registered_at DESC);

                CREATE TABLE IF NOT EXISTS relational_prediction_scores (
                    score_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    prediction_id TEXT NOT NULL,
                    evidence_event_ids_json TEXT NOT NULL,
                    hit_criteria_json TEXT NOT NULL,
                    miss_criteria_json TEXT NOT NULL,
                    resolution_class TEXT NOT NULL,
                    state TEXT NOT NULL,
                    state_label TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_prediction_scores
                    ON relational_prediction_scores(prediction_id,created_at);
                """
            )
            # Upgrade existing prediction databases without resetting registered rows.
            columns = {row["name"] for row in c.execute("PRAGMA table_info(relational_predictions)")}
            if "source_ref" not in columns:
                c.execute("ALTER TABLE relational_predictions ADD COLUMN source_ref TEXT")

    def register(
        self,
        *,
        relation_id: str,
        code: str,
        title: str,
        prediction_text: str,
        evidence_cutoff: str,
        hit_conditions: list[Any],
        miss_conditions: list[Any],
        basis_event_ids: list[str] | None = None,
        observation_window: str | None = None,
        confidence: float = 0.5,
        naturalistic_only: bool = True,
        model_epoch: str = "epoch-1",
        source_ref: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        require_no_stage_match_probability(source_ref, model_epoch)
        require_no_personal_hypothesis_register_v2(source_ref, model_epoch)
        if not naturalistic_only:
            raise ValueError("relational predictions must be naturalistic-only")
        if not isinstance(hit_conditions, list) or not isinstance(miss_conditions, list):
            raise ValueError("hit_conditions and miss_conditions must be lists")
        if not hit_conditions or not miss_conditions:
            raise ValueError("prediction requires explicit hit and miss conditions")
        code = str(code or "").strip()
        if not code:
            raise ValueError("prediction code is required")
        normalized_hits = list(hit_conditions)
        normalized_misses = list(miss_conditions)
        normalized_source_ref = str(source_ref or "").strip()[:2000] or None
        with self.store.connect() as c:
            existing_row = c.execute(
                """
                SELECT * FROM relational_predictions
                WHERE relation_id=? AND code=?
                """,
                (relation_id, code),
            ).fetchone()
        if existing_row is not None:
            existing = self._prediction(existing_row)
            expected = {
                "title": str(title or "").strip()[:500],
                "prediction_text": str(prediction_text or "").strip()[:12000],
                "evidence_cutoff": str(evidence_cutoff or "").strip()[:120],
                "observation_window": (
                    str(observation_window or "").strip()[:1000] or None
                ),
                "hit_conditions": normalized_hits,
                "miss_conditions": normalized_misses,
                "naturalistic_only": True,
                "source_ref": normalized_source_ref,
            }
            actual = {
                key: existing.get(key)
                for key in expected
            }
            if actual != expected:
                raise ValueError(
                    "prediction code already exists with different frozen definition"
                )
            existing["deduplicated"] = True
            return existing

        forecast = self.store.create_forecast(
            relation_id=relation_id,
            evidence_cutoff=evidence_cutoff,
            claims={
                "code": code,
                "title": title,
                "prediction": prediction_text,
                "observation_window": observation_window,
                "source_ref": normalized_source_ref,
            },
            falsification={
                "hit_conditions": hit_conditions,
                "miss_conditions": miss_conditions,
            },
            basis_event_ids=basis_event_ids or [],
            confidence=confidence,
            model_epoch=model_epoch,
            actor=actor,
        )
        prediction_id = "rel-pred-" + uuid.uuid4().hex
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_predictions(
                    prediction_id,relation_id,forecast_id,code,title,prediction_text,
                    evidence_cutoff,observation_window,hit_conditions_json,miss_conditions_json,
                    naturalistic_only,state,resolution_class,state_label,registered_at,closed_at,source_ref
                ) VALUES(?,?,?,?,?,?,?,?,?,?,1,'OPEN','open','OPEN',?,NULL,?)
                """,
                (
                    prediction_id,
                    relation_id,
                    forecast["forecast_id"],
                    code,
                    str(title or "").strip()[:500],
                    str(prediction_text or "").strip()[:12000],
                    str(evidence_cutoff or "").strip()[:120],
                    str(observation_window or "").strip()[:1000] or None,
                    _json(hit_conditions),
                    _json(miss_conditions),
                    now(),
                    normalized_source_ref,
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "PREDICTION_PREREGISTERED",
                "prediction",
                prediction_id,
                actor=actor,
                payload={
                    "code": code,
                    "forecast_id": forecast["forecast_id"],
                    "naturalistic_only": True,
                    "source_ref": normalized_source_ref,
                },
            )
            row = c.execute(
                "SELECT * FROM relational_predictions WHERE prediction_id=?",
                (prediction_id,),
            ).fetchone()
        item = self._prediction(row)
        item["deduplicated"] = False
        return item

    @staticmethod
    def _prediction(row) -> dict[str, Any]:
        item = dict(row)
        item["hit_conditions"] = _decode(item.pop("hit_conditions_json"), [])
        item["miss_conditions"] = _decode(item.pop("miss_conditions_json"), [])
        item["naturalistic_only"] = bool(item["naturalistic_only"])
        return item

    def score(
        self,
        *,
        prediction_id: str,
        evidence_event_ids: list[str],
        hit_criteria: dict[str, Any],
        miss_criteria: dict[str, Any],
        resolution_class: str,
        state: str,
        state_label: str,
        notes: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        resolution_class = str(resolution_class or "").strip().lower()
        state = str(state or "").strip().upper()
        if resolution_class not in RESOLUTION_CLASSES:
            raise ValueError("unsupported resolution_class")
        if state not in REGISTER_STATES:
            raise ValueError("unsupported prediction state")
        if state == "HIT" and resolution_class != "hit":
            raise ValueError("HIT state requires hit resolution_class")
        if state == "MISS" and resolution_class != "miss":
            raise ValueError("MISS state requires miss resolution_class")
        ids = sorted({str(value).strip() for value in evidence_event_ids if str(value).strip()})
        with self.store.connect() as c:
            prediction = c.execute(
                "SELECT * FROM relational_predictions WHERE prediction_id=?",
                (prediction_id,),
            ).fetchone()
            if prediction is None:
                raise KeyError(prediction_id)
            relation_id = str(prediction["relation_id"])
            if ids:
                placeholders = ",".join("?" for _ in ids)
                rows = c.execute(
                    f"""
                    SELECT event_id,metadata_json
                    FROM evidence_events
                    WHERE relation_id=? AND event_id IN ({placeholders})
                    """,
                    (relation_id, *ids),
                ).fetchall()
                if len(rows) != len(ids):
                    raise ValueError("prediction score references unknown evidence event")
                for row in rows:
                    metadata = _decode(row["metadata_json"], {})
                    if bool(metadata.get("manufactured_for_prediction_test", False)):
                        raise ValueError(
                            "manufactured relational behavior cannot score naturalistic prediction"
                        )
            score_id = "rel-pred-score-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO relational_prediction_scores VALUES(
                    ?,?,?,?,?,?,?,?,?,?,?
                )
                """,
                (
                    score_id,
                    relation_id,
                    prediction_id,
                    _json(ids),
                    _json(hit_criteria or {}),
                    _json(miss_criteria or {}),
                    resolution_class,
                    state,
                    str(state_label or state).strip()[:1000],
                    str(notes or "").strip()[:8000],
                    now(),
                ),
            )
            c.execute(
                """
                UPDATE relational_predictions
                SET state=?,resolution_class=?,state_label=?
                WHERE prediction_id=?
                """,
                (
                    state,
                    resolution_class,
                    str(state_label or state).strip()[:1000],
                    prediction_id,
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "PREDICTION_SCORED",
                "prediction_score",
                score_id,
                actor=actor,
                payload={
                    "prediction_id": prediction_id,
                    "state": state,
                    "resolution_class": resolution_class,
                    "evidence_event_ids": ids,
                },
            )
        return {
            "ok": True,
            "score_id": score_id,
            "prediction_id": prediction_id,
            "state": state,
            "resolution_class": resolution_class,
            "state_label": str(state_label or state).strip(),
            "evidence_event_ids": ids,
            "hit_criteria": hit_criteria or {},
            "miss_criteria": miss_criteria or {},
            "notes": notes,
            "naturalistic_only": True,
            "manufactured_test_behavior_used": False,
        }

    def close(
        self,
        prediction_id: str,
        *,
        outcome: Any,
        error_score: float,
        state_label: str,
        actor: str = "system",
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            row = c.execute(
                "SELECT * FROM relational_predictions WHERE prediction_id=?",
                (prediction_id,),
            ).fetchone()
            if row is None:
                raise KeyError(prediction_id)
            if row["resolution_class"] not in {"hit", "miss"}:
                raise ValueError(
                    "prediction must be scored hit or miss before final close"
                )
            relation_id = str(row["relation_id"])
        forecast = self.store.resolve_forecast(
            row["forecast_id"],
            outcome=outcome,
            error_score=error_score,
            actor=actor,
        )
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_predictions
                SET state='CLOSED',state_label=?,closed_at=?
                WHERE prediction_id=?
                """,
                (str(state_label or "CLOSED")[:1000], now(), prediction_id),
            )
            self.store._audit(
                c,
                relation_id,
                "PREDICTION_CLOSED",
                "prediction",
                prediction_id,
                actor=actor,
                payload={
                    "forecast_id": row["forecast_id"],
                    "resolution_class": row["resolution_class"],
                    "error_score": float(error_score),
                },
            )
            updated = c.execute(
                "SELECT * FROM relational_predictions WHERE prediction_id=?",
                (prediction_id,),
            ).fetchone()
        return {
            "ok": True,
            "prediction": self._prediction(updated),
            "forecast": forecast,
        }

    def state(self, relation_id: str, *, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(500, int(limit)))
        with self.store.connect() as c:
            predictions = c.execute(
                """
                SELECT * FROM relational_predictions
                WHERE relation_id=? ORDER BY registered_at DESC LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
            scores = c.execute(
                """
                SELECT * FROM relational_prediction_scores
                WHERE relation_id=? ORDER BY created_at DESC LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        return {
            "ok": True,
            "schema": "MSC-RELATIONAL-PREDICTION-REGISTER-1.0",
            "relation_id": relation_id,
            "predictions": [self._prediction(row) for row in predictions],
            "scores": [
                {
                    **dict(row),
                    "evidence_event_ids": _decode(
                        row["evidence_event_ids_json"], []
                    ),
                    "hit_criteria": _decode(row["hit_criteria_json"], {}),
                    "miss_criteria": _decode(row["miss_criteria_json"], {}),
                }
                for row in scores
            ],
            "laws": {
                "naturalistic_only": True,
                "manufactured_behavior_allowed": False,
                "prediction_error_equals_relationship_failure": False,
                "conditional_route_equals_permission": False,
                "prediction_output_moves_formal_state": False,
            },
        }
