"""CAP-190 frozen long-range forecast.

CAP-190 freezes an explicit long-range model forecast against the exact state available at
an evidence cutoff. The output is TIER3 / MODEL-DERIVED, never source evidence,
and cannot feed back into live relational/source state.

This engine intentionally does not invent a probability or forecast when the
cutoff state or model output is missing. CAP-188 owns the daily horizon, CAP-189 owns the seven-day horizon,
CAP-191 owns preregistered predictions, and CAP-192 owns forecast scoring.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, datetime, timezone
from typing import Any


SCHEMA = "MSC-FROZEN-LONG-RANGE-FORECAST-1.0"
ERROR = "MSC-FROZEN-LONG-RANGE-FORECAST-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3", "derived"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _aware_instant(value: str, field: str) -> datetime:
    text = str(value or "").strip()
    if not text:
        raise ValueError(ERROR + f": {field} is required")
    try:
        instant = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(
            ERROR + f": {field} must be ISO-8601"
        ) from exc
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError(
            ERROR + f": {field} must be timezone-aware"
        )
    return instant


class FrozenLongRangeForecastEngine:
    """Persist immutable long-range forecast receipts at a frozen cutoff."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS frozen_long_range_forecast_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    forecast_start_date TEXT NOT NULL,
                    forecast_end_date TEXT NOT NULL,
                    evidence_cutoff TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    historical INTEGER NOT NULL,
                    source_available INTEGER NOT NULL,
                    basis_available_to_engine_at TEXT,
                    basis_contradictory INTEGER NOT NULL,
                    model_output_available INTEGER NOT NULL,
                    output_source_tier TEXT,
                    state_snapshot_json TEXT NOT NULL,
                    forecast_output_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    UNIQUE(
                        relation_id,forecast_start_date,
                        forecast_end_date,evidence_cutoff
                    )
                );
                CREATE INDEX IF NOT EXISTS idx_frozen_long_range_forecast_scope
                    ON frozen_long_range_forecast_evaluations(
                        relation_id,forecast_start_date,
                        forecast_end_date,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _normalize_forecast_start_date(cls, raw: Any) -> str:
        value = cls._clean(raw, 20)
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(
                ERROR + ": forecast_start_date must be ISO YYYY-MM-DD"
            ) from exc
        if parsed.isoformat() != value:
            raise ValueError(
                ERROR + ": forecast_start_date must be ISO YYYY-MM-DD"
            )
        return value

    @classmethod
    def _normalize_forecast_end_date(cls, raw: Any) -> str:
        value = cls._clean(raw, 20)
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(
                ERROR + ": forecast_end_date must be ISO YYYY-MM-DD"
            ) from exc
        if parsed.isoformat() != value:
            raise ValueError(
                ERROR + ": forecast_end_date must be ISO YYYY-MM-DD"
            )
        return value

    @classmethod
    def _normalize_window(
        cls,
        forecast_start_date: Any,
        forecast_end_date: Any,
    ) -> tuple[str, str, int]:
        start = cls._normalize_forecast_start_date(
            forecast_start_date
        )
        end = cls._normalize_forecast_end_date(forecast_end_date)
        window_days = (
            date.fromisoformat(end) - date.fromisoformat(start)
        ).days + 1
        if window_days < 8:
            raise ValueError(
                ERROR
                + ": long-range forecast window must span "
                + "at least 8 inclusive days"
            )
        return start, end, window_days

    @classmethod
    def _normalize_state_snapshot(
        cls,
        raw: Any,
        *,
        cutoff: str,
    ) -> dict[str, Any]:
        if raw is None:
            raw = {"source_available": False}
        if not isinstance(raw, dict):
            raise ValueError(
                ERROR + ": state_at_cutoff must be an object"
            )
        source_available = raw.get("source_available")
        if not isinstance(source_available, bool):
            raise ValueError(
                ERROR
                + ": state_at_cutoff source_available must be boolean"
            )
        if not source_available:
            return {
                "source_available": False,
                "state": None,
                "source_ref": (
                    cls._clean(raw.get("source_ref"), 2000) or None
                ),
                "source_tier": None,
                "source_horizon": None,
                "observed_at": None,
                "available_to_engine_at": None,
                "contradictory": False,
            }

        state = raw.get("state")
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(
            raw.get("source_tier"),
            30,
        ).lower()
        source_horizon = cls._clean(
            raw.get("source_horizon"),
            200,
        )
        observed_at = cls._clean(raw.get("observed_at"), 120)
        available_at = cls._clean(
            raw.get("available_to_engine_at"),
            120,
        )
        contradictory = raw.get("contradictory", False)

        if not isinstance(state, dict):
            raise ValueError(
                ERROR
                + ": available state_at_cutoff requires state object"
            )
        if not all(
            (
                source_ref,
                source_horizon,
                observed_at,
                available_at,
            )
        ):
            raise ValueError(
                ERROR
                + ": state_at_cutoff identity/provenance fields are required"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(
                ERROR + ": state_at_cutoff source_tier is unsupported"
            )
        if not isinstance(contradictory, bool):
            raise ValueError(
                ERROR
                + ": state_at_cutoff contradictory must be boolean"
            )

        cutoff_instant = _aware_instant(cutoff, "evidence_cutoff")
        available_instant = _aware_instant(
            available_at,
            "available_to_engine_at",
        )
        _aware_instant(observed_at, "observed_at")
        if available_instant > cutoff_instant:
            raise ValueError(
                ERROR
                + ": state_at_cutoff includes information unavailable "
                + "at evidence_cutoff"
            )

        return {
            "source_available": True,
            "state": state,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "available_to_engine_at": available_at,
            "contradictory": contradictory,
        }

    @classmethod
    def _normalize_forecast_output(
        cls,
        raw: Any,
    ) -> dict[str, Any]:
        if raw is None:
            return {
                "output_available": False,
                "summary": None,
                "claims": [],
                "uncertainty": None,
                "confidence": None,
                "model_id": None,
                "model_version": None,
            }
        if not isinstance(raw, dict):
            raise ValueError(
                ERROR + ": forecast_output must be an object or null"
            )
        summary = cls._clean(raw.get("summary"), 12000)
        claims = raw.get("claims", [])
        if not summary:
            raise ValueError(
                ERROR + ": forecast_output summary is required"
            )
        if not isinstance(claims, list):
            raise ValueError(
                ERROR + ": forecast_output claims must be a list"
            )
        confidence = raw.get("confidence")
        if confidence is not None:
            if (
                isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))
                or not 0.0 <= float(confidence) <= 1.0
            ):
                raise ValueError(
                    ERROR
                    + ": forecast_output confidence must be 0..1 or null"
                )
            confidence = float(confidence)
        return {
            "output_available": True,
            "summary": summary,
            "claims": claims,
            "uncertainty": (
                cls._clean(raw.get("uncertainty"), 8000) or None
            ),
            "confidence": confidence,
            "model_id": (
                cls._clean(raw.get("model_id"), 300) or None
            ),
            "model_version": (
                cls._clean(raw.get("model_version"), 300) or None
            ),
        }

    @staticmethod
    def _decision(
        snapshot: dict[str, Any],
        output: dict[str, Any],
        *,
        historical: bool,
    ) -> dict[str, Any]:
        if not snapshot["source_available"]:
            result_state = "UNKNOWN_NO_LONG_RANGE_FORECAST_BASIS"
            status = "UNKNOWN_NO_DATA"
        elif snapshot["contradictory"]:
            result_state = "CONTRADICTORY_LONG_RANGE_FORECAST_BASIS"
            status = "CONTRADICTION_PRESERVED"
        elif not output["output_available"]:
            result_state = "UNKNOWN_NO_LONG_RANGE_FORECAST_OUTPUT"
            status = "UNKNOWN_PARTIAL_DATA"
        elif historical:
            result_state = "HISTORICAL_FROZEN_LONG_RANGE_FORECAST"
            status = "HISTORICAL_ONLY"
        else:
            result_state = "FROZEN_LONG_RANGE_FORECAST"
            status = "FROZEN"
        return {
            "result_state": result_state,
            "status": status,
            "forecast_output_frozen": bool(
                snapshot["source_available"]
                and not snapshot["contradictory"]
                and output["output_available"]
            ),
            "output_source_tier": (
                OUTPUT_SOURCE_TIER
                if output["output_available"]
                else None
            ),
        }

    @staticmethod
    def _result(
        decision: dict[str, Any],
        *,
        forecast_start_date: str,
        forecast_end_date: str,
        forecast_window_days: int,
    ) -> dict[str, Any]:
        return {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "forecast_output_frozen": decision[
                "forecast_output_frozen"
            ],
            "output_source_tier": decision["output_source_tier"],
            "forecast_horizon": "LONG_RANGE",
            "forecast_window_days": forecast_window_days,
            "forecast_window_inclusive": True,
            "forecast_start_date": forecast_start_date,
            "forecast_end_date": forecast_end_date,
            "state_at_cutoff_locked": True,
            "evidence_cutoff_locked": True,
            "late_evidence_included": False,
            "model_output_is_source_evidence": False,
            "forecast_output_upgrades_source_tier": False,
            "forecast_output_mutates_source_state": False,
            "forecast_output_mutates_live_state": False,
            "forecast_output_mutates_counterpart_state": False,
            "forecast_output_mutates_relationship_state": False,
            "forecast_output_mutates_relationship_wall": False,
            "forecast_output_mutates_gates": False,
            "forecast_output_mutates_consent": False,
            "forecast_output_mutates_calibration": False,
            "forecast_output_executes_behavior": False,
            "future_outcome_used_to_rewrite_forecast": False,
            "automatic_feedback_into_source_state": False,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-190",
            "audit_unit": "LT-AUDIT-MIG-190",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": ["C11"],
            "work_type": "FORECAST",
            "owner": "Forecast/Long-Range Forecast",
            "migration_destination":
                "MSC Relational Prediction/Forecast",
            "input_contract": "STATE_AT_CUTOFF",
            "runtime_role": "PROSPECTIVE_MODEL_FROZEN_CUTOFF",
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "output_is_source_evidence": False,
            "mutation_authority": "SANDBOX_MODEL_OUTPUT_ONLY",
            "forecast_authority_downstream_presentation_can_redefine":
                False,
            "missing_source_remains_unknown": True,
            "contradictions_preserved": True,
            "late_evidence_retroactively_enters_frozen_forecast": False,
            "future_outcome_rewrites_frozen_forecast": False,
            "numeric_probability_required": False,
            "numeric_probability_invented_when_absent": False,
            "historical_forecast_self_promotes_live": False,
            "long_range_window_is_explicit": True,
            "minimum_long_range_window_days": 8,
            "default_long_range_duration_invented": False,
            "cap_188_daily_forecast_implemented_here": False,
            "cap_189_seven_day_forecast_implemented_here": False,
            "cap_191_prediction_register_implemented_here": False,
            "cap_192_forecast_scoring_implemented_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["historical"] = bool(item["historical"])
        item["source_available"] = bool(item["source_available"])
        item["basis_contradictory"] = bool(
            item["basis_contradictory"]
        )
        item["model_output_available"] = bool(
            item["model_output_available"]
        )
        item["state_at_cutoff"] = json.loads(
            item.pop("state_snapshot_json")
        )
        item["forecast_output"] = json.loads(
            item.pop("forecast_output_json")
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Forecast/Long-Range Forecast"
        item["source_evidence_mutated"] = False
        item["live_state_mutated"] = False
        item["counterpart_state_mutated"] = False
        item["relationship_state_mutated"] = False
        item["relationship_wall_mutated"] = False
        item["gates_mutated"] = False
        item["consent_mutated"] = False
        item["calibration_mutated"] = False
        item["automatic_behavior_executed"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        forecast_start_date: str,
        forecast_end_date: str,
        evidence_cutoff: str,
        state_at_cutoff: dict[str, Any] | None = None,
        forecast_output: dict[str, Any] | None = None,
        historical: bool = False,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        (
            normalized_date,
            normalized_end_date,
            forecast_window_days,
        ) = self._normalize_window(
            forecast_start_date,
            forecast_end_date,
        )
        cutoff = self._clean(evidence_cutoff, 120)
        _aware_instant(cutoff, "evidence_cutoff")
        if not isinstance(historical, bool):
            raise ValueError(ERROR + ": historical must be boolean")

        snapshot = self._normalize_state_snapshot(
            state_at_cutoff,
            cutoff=cutoff,
        )
        output = self._normalize_forecast_output(forecast_output)
        decision = self._decision(
            snapshot,
            output,
            historical=historical,
        )
        result = self._result(
            decision,
            forecast_start_date=normalized_date,
            forecast_end_date=normalized_end_date,
            forecast_window_days=forecast_window_days,
        )
        metadata = self._metadata()
        source_manifest = {
            "relation_id": relation_id,
            "forecast_start_date": normalized_date,
            "forecast_end_date": normalized_end_date,
            "forecast_window_days": forecast_window_days,
            "evidence_cutoff": cutoff,
            "historical": historical,
            "state_at_cutoff": snapshot,
            "forecast_output": output,
            "source_contract": {
                "forecast_horizon": "LONG_RANGE",
                "forecast_window_days": forecast_window_days,
                "forecast_window_inclusive": True,
                "minimum_long_range_window_days": 8,
                "reads_state_at_cutoff_only": True,
                "forecast_definition_is_frozen": True,
                "late_evidence_can_rewrite_definition": False,
                "future_outcome_can_rewrite_definition": False,
                "missing_source_remains_unknown": True,
                "contradictions_preserved": True,
                "output_source_tier": OUTPUT_SOURCE_TIER,
                "model_output_is_source_evidence": False,
                "model_output_can_feed_back_into_source_state": False,
            },
        }
        source_hash = _sha(
            {
                "source_manifest": source_manifest,
                "result": result,
            }
        )
        fingerprint = _sha(
            {
                "source_manifest_sha256": source_hash,
                "metadata": metadata,
            }
        )

        with self.store.connect() as con:
            existing_scope = con.execute(
                """
                SELECT * FROM frozen_long_range_forecast_evaluations
                WHERE relation_id=? AND forecast_start_date=?
                  AND forecast_end_date=? AND evidence_cutoff=?
                """,
                (
                    relation_id,
                    normalized_date,
                    normalized_end_date,
                    cutoff,
                ),
            ).fetchone()
        if existing_scope is not None:
            existing = self._item(existing_scope)
            if existing["evaluation_fingerprint"] != fingerprint:
                raise ValueError(
                    ERROR
                    + ": frozen long-range forecast already exists with "
                    + "different definition at this cutoff"
                )
            verification = self.verify_evaluation(
                existing["evaluation_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing forecast failed readback verification"
                )
            existing["verification"] = verification
            existing["deduplicated"] = True
            return existing

        evaluation_id = "frozen-long-range-" + uuid.uuid4().hex
        created_at = _now()
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO frozen_long_range_forecast_evaluations(
                    evaluation_id,relation_id,forecast_start_date,
                    forecast_end_date,evidence_cutoff,result_state,
                    status,historical,
                    source_available,basis_available_to_engine_at,
                    basis_contradictory,model_output_available,
                    output_source_tier,state_snapshot_json,
                    forecast_output_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    normalized_date,
                    normalized_end_date,
                    cutoff,
                    decision["result_state"],
                    decision["status"],
                    1 if historical else 0,
                    1 if snapshot["source_available"] else 0,
                    snapshot["available_to_engine_at"],
                    1 if snapshot["contradictory"] else 0,
                    1 if output["output_available"] else 0,
                    decision["output_source_tier"],
                    _json(snapshot),
                    _json(output),
                    _json(result),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    created_at,
                ),
            )
            row = con.execute(
                """
                SELECT * FROM frozen_long_range_forecast_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()

        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        if not item["verification"]["ok"]:
            raise RuntimeError(
                ERROR + ": persisted forecast failed verification"
            )
        item["deduplicated"] = False
        return item

    def verify_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        if not evaluation_id:
            raise ValueError(ERROR + ": evaluation_id is required")
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM frozen_long_range_forecast_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        manifest = item["source_manifest"]
        errors: list[str] = []
        try:
            (
                expected_start_date,
                expected_end_date,
                expected_window_days,
            ) = self._normalize_window(
                manifest.get("forecast_start_date"),
                manifest.get("forecast_end_date"),
            )
        except (TypeError, ValueError):
            expected_start_date = None
            expected_end_date = None
            expected_window_days = None
            errors.append("forecast_window_mismatch")
        if (
            manifest.get("forecast_start_date") != expected_start_date
            or manifest.get("forecast_end_date") != expected_end_date
            or manifest.get("forecast_window_days")
            != expected_window_days
        ):
            errors.append("forecast_window_mismatch")

        expected_decision = self._decision(
            manifest["state_at_cutoff"],
            manifest["forecast_output"],
            historical=manifest["historical"],
        )
        expected_result = self._result(
            expected_decision,
            forecast_start_date=(
                expected_start_date
                or str(manifest.get("forecast_start_date") or "")
            ),
            forecast_end_date=(
                expected_end_date
                or str(manifest.get("forecast_end_date") or "")
            ),
            forecast_window_days=(
                expected_window_days
                if expected_window_days is not None
                else -1
            ),
        )
        expected_hash = _sha(
            {
                "source_manifest": manifest,
                "result": item["result"],
            }
        )
        expected_fingerprint = _sha(
            {
                "source_manifest_sha256": expected_hash,
                "metadata": item["metadata"],
            }
        )
        for key in (
            "relation_id",
            "forecast_start_date",
            "forecast_end_date",
            "evidence_cutoff",
            "historical",
        ):
            if manifest.get(key) != item.get(key):
                errors.append(key + "_mismatch")
        expected_fields = {
            "result_state": expected_decision["result_state"],
            "status": expected_decision["status"],
            "source_available": bool(
                manifest["state_at_cutoff"]["source_available"]
            ),
            "basis_available_to_engine_at": manifest[
                "state_at_cutoff"
            ]["available_to_engine_at"],
            "basis_contradictory": bool(
                manifest["state_at_cutoff"]["contradictory"]
            ),
            "model_output_available": bool(
                manifest["forecast_output"]["output_available"]
            ),
            "output_source_tier": expected_decision[
                "output_source_tier"
            ],
        }
        for key, value in expected_fields.items():
            if item.get(key) != value:
                errors.append(key + "_mismatch")
        if item["state_at_cutoff"] != manifest["state_at_cutoff"]:
            errors.append("state_snapshot_manifest_mismatch")
        if item["forecast_output"] != manifest["forecast_output"]:
            errors.append("forecast_output_manifest_mismatch")
        if item["result"] != expected_result:
            errors.append("result_payload_mismatch")
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("source_manifest_sha256_mismatch")
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("evaluation_fingerprint_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("metadata_contract_mismatch")

        return {
            "ok": not errors,
            "evaluation_id": evaluation_id,
            "schema": SCHEMA,
            "errors": sorted(set(errors)),
        }

    def latest_evaluation(
        self,
        relation_id: str,
        *,
        forecast_start_date: str | None = None,
        forecast_end_date: str | None = None,
    ) -> dict[str, Any] | None:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        params: list[Any] = [relation_id]
        where = ["relation_id=?"]
        if forecast_start_date:
            where.append("forecast_start_date=?")
            params.append(
                self._normalize_forecast_start_date(forecast_start_date)
            )
        if forecast_end_date:
            where.append("forecast_end_date=?")
            params.append(
                self._normalize_forecast_end_date(forecast_end_date)
            )
        sql = (
            "SELECT * FROM frozen_long_range_forecast_evaluations WHERE "
            + " AND ".join(where)
            + " ORDER BY created_at DESC,evaluation_id DESC LIMIT 1"
        )
        with self.store.connect() as con:
            row = con.execute(sql, params).fetchone()
        return self._item(row) if row is not None else None

    def list_evaluations(
        self,
        relation_id: str,
        *,
        forecast_start_date: str | None = None,
        forecast_end_date: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        params: list[Any] = [relation_id]
        where = ["relation_id=?"]
        if forecast_start_date:
            where.append("forecast_start_date=?")
            params.append(
                self._normalize_forecast_start_date(forecast_start_date)
            )
        if forecast_end_date:
            where.append("forecast_end_date=?")
            params.append(
                self._normalize_forecast_end_date(forecast_end_date)
            )
        params.append(limit)
        sql = (
            "SELECT * FROM frozen_long_range_forecast_evaluations WHERE "
            + " AND ".join(where)
            + " ORDER BY created_at DESC,evaluation_id DESC LIMIT ?"
        )
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]
