"""CAP-192 forecast/prediction outcome scoring.

CAP-192 scores an immutable CAP-191 preregistered prediction only from
naturalistic outcome evidence. Scoring is append-only model/calibration evidence:
it never rewrites the frozen prediction definition, never upgrades model output
to source evidence, and never mutates live relational, wall, gate, or consent
state. CAP-193 owns learning from forecast errors.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any

from services.relational.msc_prediction_register import PredictionRegisterEngine


SCHEMA = "MSC-FORECAST-OUTCOME-SCORING-1.0"
ERROR = "MSC-FORECAST-OUTCOME-SCORING-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"
RESOLUTION_CLASSES = {"UNRESOLVED", "PARTIAL", "HIT", "MISS"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _aware_instant(value: str, field: str) -> datetime:
    text = str(value or "").strip()
    if not text:
        raise ValueError(ERROR + f": {field} is required")
    try:
        instant = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(ERROR + f": {field} must be ISO-8601") from exc
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError(ERROR + f": {field} must be timezone-aware")
    return instant


class ForecastOutcomeScoringEngine:
    """Persist CAP-192 append-only outcome-score receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self.predictions = PredictionRegisterEngine(store)
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS forecast_outcome_scores (
                    score_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    prediction_entry_id TEXT NOT NULL,
                    prediction_code TEXT NOT NULL,
                    resolution_class TEXT NOT NULL,
                    outcome_summary TEXT NOT NULL,
                    evidence_event_ids_json TEXT NOT NULL,
                    hit_criteria_json TEXT NOT NULL,
                    miss_criteria_json TEXT NOT NULL,
                    error_score REAL,
                    notes TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    score_fingerprint TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(prediction_entry_id)
                        REFERENCES prediction_register_entries(entry_id)
                );
                CREATE INDEX IF NOT EXISTS idx_forecast_outcome_scope
                    ON forecast_outcome_scores(
                        relation_id,prediction_entry_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _criteria(raw: Any, field: str) -> dict[str, Any]:
        if raw is None:
            return {}
        if not isinstance(raw, dict):
            raise ValueError(ERROR + f": {field} must be an object")
        return raw

    @staticmethod
    def _error_score(raw: Any) -> float | None:
        if raw is None:
            return None
        if (
            isinstance(raw, bool)
            or not isinstance(raw, (int, float))
            or not 0.0 <= float(raw) <= 1.0
        ):
            raise ValueError(
                ERROR + ": error_score must be 0..1 or null"
            )
        return float(raw)

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-192",
            "audit_unit": "LT-AUDIT-MIG-192",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": ["C11"],
            "owner": "Forecast/Scoring",
            "work_type": "FORECAST/LEARNING LOOP",
            "migration_destination": "MSC Relational Prediction/Forecast",
            "input_contract": "FROZEN_CLAIM_PLUS_NATURALISTIC_OUTCOME",
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "append_only_score_receipts": True,
            "frozen_prediction_definition_rewritten": False,
            "manufactured_behavior_allowed": False,
            "numeric_error_score_required": False,
            "numeric_error_score_invented_when_absent": False,
            "cap_193_forecast_error_learning_implemented_here": False,
            "cap_194_type_separation_implemented_here": False,
            "cap_195_simulation_firewall_implemented_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _authority() -> dict[str, Any]:
        return {
            "scoring_output_is_source_evidence": False,
            "scoring_output_moves_formal_state": False,
            "scoring_output_mutates_source_state": False,
            "scoring_output_mutates_live_state": False,
            "scoring_output_mutates_counterpart_state": False,
            "scoring_output_mutates_relationship_state": False,
            "scoring_output_mutates_relationship_wall": False,
            "scoring_output_mutates_gates": False,
            "scoring_output_mutates_consent": False,
            "scoring_output_mutates_calibration": False,
            "scoring_output_executes_behavior": False,
            "downstream_presentation_can_redefine_score": False,
        }

    def _prediction_row(self, prediction_entry_id: str) -> dict[str, Any]:
        prediction_entry_id = self._clean(prediction_entry_id, 300)
        if not prediction_entry_id:
            raise ValueError(ERROR + ": prediction_entry_id is required")
        verification = self.predictions.verify_entry(prediction_entry_id)
        if not verification["ok"]:
            raise RuntimeError(
                ERROR + ": prediction failed CAP-191 readback verification"
            )
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT entry_id,relation_id,code,title,claim_text,
                       evidence_cutoff,observation_window,
                       hit_conditions_json,miss_conditions_json,
                       confidence,naturalistic_only,source_ref,model_epoch,
                       source_manifest_sha256,entry_fingerprint
                FROM prediction_register_entries
                WHERE entry_id=?
                """,
                (prediction_entry_id,),
            ).fetchone()
        if row is None:
            raise KeyError(prediction_entry_id)
        item = dict(row)
        item["hit_conditions"] = json.loads(
            item.pop("hit_conditions_json")
        )
        item["miss_conditions"] = json.loads(
            item.pop("miss_conditions_json")
        )
        item["naturalistic_only"] = bool(item["naturalistic_only"])
        if not item["naturalistic_only"]:
            raise ValueError(
                ERROR + ": prediction must be naturalistic-only"
            )
        return item

    def _outcome_evidence(
        self,
        relation_id: str,
        raw: Any,
        *,
        evidence_cutoff: str,
    ) -> tuple[list[str], list[dict[str, Any]]]:
        if not isinstance(raw, list):
            raise ValueError(
                ERROR + ": evidence_event_ids must be a non-empty list"
            )
        ids = sorted(
            {
                self._clean(value, 300)
                for value in raw
                if self._clean(value, 300)
            }
        )
        if not ids:
            raise ValueError(
                ERROR + ": evidence_event_ids must be a non-empty list"
            )
        placeholders = ",".join("?" for _ in ids)
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT event_id,relation_id,source_kind,source_ref,source_tier,
                       event_origin,event_time,available_to_engine_at,
                       runtime_eligible,summary,metadata_json
                FROM evidence_events
                WHERE relation_id=? AND event_id IN ({placeholders})
                """,
                (relation_id, *ids),
            ).fetchall()
        if len(rows) != len(ids):
            raise ValueError(
                ERROR + ": outcome references unknown relation evidence"
            )
        evidence: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            metadata = json.loads(item.pop("metadata_json") or "{}")
            if bool(metadata.get("manufactured_for_prediction_test", False)):
                raise ValueError(
                    ERROR
                    + ": manufactured behavior cannot score a naturalistic "
                    + "prediction"
                )
            if not bool(item.get("runtime_eligible", 1)):
                raise ValueError(
                    ERROR + ": non-runtime evidence cannot score outcome"
                )
            if str(item.get("source_tier") or "").lower() == "tier3":
                raise ValueError(
                    ERROR
                    + ": model-derived Tier-3 evidence cannot score a "
                    + "naturalistic prediction outcome"
                )
            cutoff = _aware_instant(evidence_cutoff, "evidence_cutoff")
            available = _aware_instant(
                item["available_to_engine_at"],
                "available_to_engine_at",
            )
            if available <= cutoff:
                raise ValueError(
                    ERROR
                    + ": outcome evidence must become available after the "
                    + "frozen prediction cutoff"
                )
            item["runtime_eligible"] = bool(item["runtime_eligible"])
            item["metadata"] = metadata
            evidence.append(item)
        evidence.sort(key=lambda x: x["event_id"])
        return ids, evidence

    def _item(self, row: Any) -> dict[str, Any]:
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
        item["schema"] = SCHEMA
        item["owner"] = "Forecast/Scoring"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["authority"] = self._authority()
        item["metadata"] = self._metadata()
        item["outcome_scored"] = True
        item["frozen_prediction_definition_rewritten"] = False
        item["formal_state_mutated"] = False
        item["live_state_mutated"] = False
        item["automatic_behavior_executed"] = False
        return item

    def score(
        self,
        *,
        prediction_entry_id: str,
        evidence_event_ids: list[str],
        resolution_class: str,
        outcome_summary: str,
        hit_criteria: dict[str, Any] | None = None,
        miss_criteria: dict[str, Any] | None = None,
        error_score: float | None = None,
        notes: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        prediction = self._prediction_row(prediction_entry_id)
        relation_id = prediction["relation_id"]
        resolution = self._clean(
            resolution_class, 40
        ).upper()
        if resolution not in RESOLUTION_CLASSES:
            raise ValueError(
                ERROR
                + ": resolution_class must be "
                + "/".join(sorted(RESOLUTION_CLASSES))
            )
        summary = self._clean(outcome_summary, 12000)
        if not summary:
            raise ValueError(ERROR + ": outcome_summary is required")
        hit_eval = self._criteria(hit_criteria, "hit_criteria")
        miss_eval = self._criteria(miss_criteria, "miss_criteria")
        normalized_error = self._error_score(error_score)
        evidence_ids, evidence = self._outcome_evidence(
            relation_id,
            evidence_event_ids,
            evidence_cutoff=prediction["evidence_cutoff"],
        )
        normalized_notes = self._clean(notes, 8000)

        source_manifest = {
            "prediction": {
                "entry_id": prediction["entry_id"],
                "relation_id": relation_id,
                "code": prediction["code"],
                "title": prediction["title"],
                "claim": prediction["claim_text"],
                "evidence_cutoff": prediction["evidence_cutoff"],
                "observation_window": prediction["observation_window"],
                "falsifier": {
                    "hit_conditions": prediction["hit_conditions"],
                    "miss_conditions": prediction["miss_conditions"],
                },
                "confidence": prediction["confidence"],
                "source_ref": prediction["source_ref"],
                "model_epoch": prediction["model_epoch"],
                "source_manifest_sha256": (
                    prediction["source_manifest_sha256"]
                ),
                "entry_fingerprint": prediction["entry_fingerprint"],
            },
            "outcome": {
                "resolution_class": resolution,
                "summary": summary,
                "evidence_event_ids": evidence_ids,
                "evidence": evidence,
                "hit_criteria": hit_eval,
                "miss_criteria": miss_eval,
                "error_score": normalized_error,
                "notes": normalized_notes,
            },
            "source_contract": {
                "input": "frozen claim + naturalistic outcome",
                "append_only_score_receipt": True,
                "prediction_definition_rewritten": False,
                "manufactured_behavior_allowed": False,
                "numeric_error_score_required": False,
                "numeric_error_score_invented_when_absent": False,
                "forecast_error_learning_owned_here": False,
            },
        }
        source_hash = _sha(source_manifest)
        fingerprint = _sha(
            {
                "source_manifest_sha256": source_hash,
                "metadata": self._metadata(),
            }
        )

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM forecast_outcome_scores
                WHERE score_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            verification = self.verify_score(existing["score_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing score failed readback verification"
                )
            existing["verification"] = verification
            existing["deduplicated"] = True
            return existing

        score_id = "forecast-outcome-score-" + uuid.uuid4().hex
        created_at = datetime.now().astimezone().isoformat()
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO forecast_outcome_scores(
                    score_id,relation_id,prediction_entry_id,prediction_code,
                    resolution_class,outcome_summary,
                    evidence_event_ids_json,hit_criteria_json,
                    miss_criteria_json,error_score,notes,
                    source_manifest_json,source_manifest_sha256,
                    score_fingerprint,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    score_id,
                    relation_id,
                    prediction["entry_id"],
                    prediction["code"],
                    resolution,
                    summary,
                    _json(evidence_ids),
                    _json(hit_eval),
                    _json(miss_eval),
                    normalized_error,
                    normalized_notes,
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    created_at,
                ),
            )
            self.store._audit(
                con,
                relation_id,
                "FORECAST_OUTCOME_SCORED_CAP192",
                "forecast_outcome_score",
                score_id,
                actor=actor,
                payload={
                    "prediction_entry_id": prediction["entry_id"],
                    "prediction_code": prediction["code"],
                    "resolution_class": resolution,
                    "evidence_event_ids": evidence_ids,
                    "error_score": normalized_error,
                    "prediction_definition_rewritten": False,
                    "forecast_error_learning_triggered": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM forecast_outcome_scores
                WHERE score_id=?
                """,
                (score_id,),
            ).fetchone()
        item = self._item(row)
        item["deduplicated"] = False
        item["verification"] = self.verify_score(score_id)
        return item

    def latest_score(
        self,
        relation_id: str,
        *,
        prediction_entry_id: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_scores(
            relation_id,
            prediction_entry_id=prediction_entry_id,
            limit=1,
        )
        return items[0] if items else None

    def list_scores(
        self,
        relation_id: str,
        *,
        prediction_entry_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(500, int(limit)))
        prediction_entry_id = (
            self._clean(prediction_entry_id, 300) or None
        )
        sql = """
            SELECT * FROM forecast_outcome_scores
            WHERE relation_id=?
        """
        params: list[Any] = [relation_id]
        if prediction_entry_id is not None:
            sql += " AND prediction_entry_id=?"
            params.append(prediction_entry_id)
        sql += " ORDER BY created_at DESC,score_id DESC LIMIT ?"
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]

    def verify_score(self, score_id: str) -> dict[str, Any]:
        score_id = self._clean(score_id, 300)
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
        item = self._item(row)
        errors: list[str] = []
        manifest = item["source_manifest"]
        outcome = manifest.get("outcome") or {}
        prediction = manifest.get("prediction") or {}

        checks = {
            "relation_id_mismatch": (
                item["relation_id"],
                prediction.get("relation_id"),
            ),
            "prediction_entry_id_mismatch": (
                item["prediction_entry_id"],
                prediction.get("entry_id"),
            ),
            "prediction_code_mismatch": (
                item["prediction_code"],
                prediction.get("code"),
            ),
            "resolution_class_mismatch": (
                item["resolution_class"],
                outcome.get("resolution_class"),
            ),
            "outcome_summary_mismatch": (
                item["outcome_summary"],
                outcome.get("summary"),
            ),
            "evidence_event_ids_mismatch": (
                item["evidence_event_ids"],
                outcome.get("evidence_event_ids"),
            ),
            "hit_criteria_mismatch": (
                item["hit_criteria"],
                outcome.get("hit_criteria"),
            ),
            "miss_criteria_mismatch": (
                item["miss_criteria"],
                outcome.get("miss_criteria"),
            ),
            "error_score_mismatch": (
                item["error_score"],
                outcome.get("error_score"),
            ),
            "notes_mismatch": (
                item["notes"],
                outcome.get("notes"),
            ),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)
        expected_hash = _sha(manifest)
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = _sha(
            {
                "source_manifest_sha256": expected_hash,
                "metadata": self._metadata(),
            }
        )
        if expected_fingerprint != item["score_fingerprint"]:
            errors.append("score_fingerprint_mismatch")
        try:
            prediction_check = self.predictions.verify_entry(
                item["prediction_entry_id"]
            )
            if not prediction_check["ok"]:
                errors.append("prediction_readback_failed")
        except Exception:
            errors.append("prediction_readback_failed")
        return {
            "ok": not errors,
            "schema": SCHEMA,
            "score_id": score_id,
            "errors": errors,
        }
