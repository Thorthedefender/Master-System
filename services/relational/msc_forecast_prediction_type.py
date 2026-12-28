"""CAP-194 forecast-vs-prediction type separation.

CAP-194 gives Forecast an explicit type system: horizon-bound forecasts are not
preregistered prediction experiments, and prediction experiments are not
forecast reports. Classification is driven by explicit request intent only;
there is no keyword guessing, silent coercion, or simulation handling here.
CAP-195 owns the forecast-vs-simulation firewall.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any


SCHEMA = "MSC-FORECAST-PREDICTION-TYPE-SEPARATION-1.0"
ERROR = "MSC-FORECAST-PREDICTION-TYPE-SEPARATION-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"

FORECAST_HORIZONS = {
    "DAILY": {
        "canonical_type": "FORECAST",
        "subtype": "DAILY_FORECAST",
        "target_schema": "MSC-FROZEN-DAILY-FORECAST-1.0",
        "target_route": "/api/relational/forecast/frozen-daily-evaluations",
        "source_capability": "CAP-188",
    },
    "SEVEN_DAY": {
        "canonical_type": "FORECAST",
        "subtype": "SEVEN_DAY_FORECAST",
        "target_schema": "MSC-FROZEN-SEVEN-DAY-FORECAST-1.0",
        "target_route": "/api/relational/forecast/frozen-seven-day-evaluations",
        "source_capability": "CAP-189",
    },
    "LONG_RANGE": {
        "canonical_type": "FORECAST",
        "subtype": "LONG_RANGE_FORECAST",
        "target_schema": "MSC-FROZEN-LONG-RANGE-FORECAST-1.0",
        "target_route": "/api/relational/forecast/frozen-long-range-evaluations",
        "source_capability": "CAP-190",
    },
}
HORIZON_ALIASES = {
    "DAILY": "DAILY",
    "DAY": "DAILY",
    "ONE_DAY": "DAILY",
    "7_DAY": "SEVEN_DAY",
    "7-DAY": "SEVEN_DAY",
    "SEVEN_DAY": "SEVEN_DAY",
    "SEVEN-DAY": "SEVEN_DAY",
    "LONG_RANGE": "LONG_RANGE",
    "LONG-RANGE": "LONG_RANGE",
}
PREDICTION_TARGET = {
    "canonical_type": "PREDICTION",
    "subtype": "PREDICTION_EXPERIMENT",
    "target_schema": "MSC-PREDICTION-REGISTER-1.0",
    "target_route": "/api/relational/forecast/prediction-register",
    "source_capability": "CAP-191",
}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


class ForecastPredictionTypeEngine:
    """Persist immutable CAP-194 request-intent type decisions."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS forecast_prediction_type_decisions (
                    decision_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    request_intent TEXT NOT NULL,
                    canonical_type TEXT NOT NULL,
                    subtype TEXT NOT NULL,
                    forecast_horizon TEXT,
                    target_schema TEXT NOT NULL,
                    target_route TEXT NOT NULL,
                    target_source_capability TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    decision_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_forecast_prediction_type_scope
                    ON forecast_prediction_type_decisions(
                        relation_id,created_at DESC,request_intent
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _intent(cls, raw: Any) -> str:
        value = cls._clean(raw, 80).upper().replace("-", "_")
        if not value:
            raise ValueError(ERROR + ": request_intent is required")
        if value == "SIMULATION":
            raise ValueError(
                ERROR
                + ": SIMULATION is outside CAP-194; CAP-195 owns the "
                + "forecast-vs-simulation firewall"
            )
        if value not in {"FORECAST", "PREDICTION"}:
            raise ValueError(
                ERROR
                + ": request_intent must be explicit FORECAST or PREDICTION"
            )
        return value

    @classmethod
    def _horizon(cls, raw: Any) -> str:
        value = cls._clean(raw, 80).upper()
        normalized = HORIZON_ALIASES.get(value)
        if normalized is None:
            raise ValueError(
                ERROR
                + ": forecast_horizon must be DAILY, SEVEN_DAY, "
                + "or LONG_RANGE"
            )
        return normalized

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-194",
            "audit_unit": "LT-AUDIT-MIG-194",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": ["C11", "VER-026"],
            "owner": "Forecast/Type System",
            "work_type": "STATE MODEL",
            "migration_destination": "MSC Relational Prediction/Forecast",
            "input_contract": "EXPLICIT_REQUEST_INTENT",
            "request_intent_inferred_from_keywords": False,
            "forecast_is_prediction": False,
            "prediction_is_forecast": False,
            "silent_type_coercion_allowed": False,
            "cap_195_simulation_firewall_implemented_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _authority() -> dict[str, Any]:
        return {
            "type_decision_is_source_evidence": False,
            "type_decision_moves_formal_state": False,
            "type_decision_mutates_source_state": False,
            "type_decision_mutates_live_state": False,
            "type_decision_mutates_counterpart_state": False,
            "type_decision_mutates_relationship_state": False,
            "type_decision_mutates_relationship_wall": False,
            "type_decision_mutates_gates": False,
            "type_decision_mutates_consent": False,
            "type_decision_mutates_calibration": False,
            "type_decision_executes_behavior": False,
            "downstream_presentation_can_redefine_type": False,
        }

    def _classification(
        self,
        *,
        request_intent: str,
        forecast_horizon: Any,
    ) -> tuple[dict[str, str], str | None]:
        if request_intent == "FORECAST":
            horizon = self._horizon(forecast_horizon)
            return dict(FORECAST_HORIZONS[horizon]), horizon
        if self._clean(forecast_horizon, 80):
            raise ValueError(
                ERROR
                + ": prediction experiments do not accept forecast_horizon"
            )
        return dict(PREDICTION_TARGET), None

    def _result(
        self,
        *,
        request_intent: str,
        target: dict[str, str],
        forecast_horizon: str | None,
    ) -> dict[str, Any]:
        is_forecast = target["canonical_type"] == "FORECAST"
        return {
            "request_intent": request_intent,
            "canonical_type": target["canonical_type"],
            "subtype": target["subtype"],
            "forecast_horizon": forecast_horizon,
            "target_schema": target["target_schema"],
            "target_route": target["target_route"],
            "target_source_capability": target["source_capability"],
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "forecast_is_prediction": False,
            "prediction_is_forecast": False,
            "is_forecast": is_forecast,
            "is_prediction": not is_forecast,
            "definition": (
                "horizon-bound model outlook/report"
                if is_forecast
                else "preregistered falsifiable prediction experiment"
            ),
            "required_downstream_contract": (
                "state at cutoff + explicit model forecast output"
                if is_forecast
                else "claim + cutoff + hit/miss falsifier"
            ),
            "request_intent_inferred_from_keywords": False,
            "silent_type_coercion_performed": False,
            "simulation_firewall_applied": False,
        }

    def _item(self, row: Any) -> dict[str, Any]:
        item = dict(row)
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["schema"] = SCHEMA
        item["owner"] = "Forecast/Type System"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["metadata"] = self._metadata()
        item["authority"] = self._authority()
        item["formal_state_mutated"] = False
        item["live_state_mutated"] = False
        item["automatic_behavior_executed"] = False
        return item

    def classify(
        self,
        *,
        relation_id: str,
        request_id: str,
        request_intent: str,
        forecast_horizon: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = self._clean(relation_id, 300)
        request_id = self._clean(request_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        if not request_id:
            raise ValueError(ERROR + ": request_id is required")
        self.store.get_relation(relation_id)

        intent = self._intent(request_intent)
        target, horizon = self._classification(
            request_intent=intent,
            forecast_horizon=forecast_horizon,
        )
        normalized_note = self._clean(note, 8000)
        result = self._result(
            request_intent=intent,
            target=target,
            forecast_horizon=horizon,
        )
        source_manifest = {
            "relation_id": relation_id,
            "request_id": request_id,
            "request_intent": intent,
            "forecast_horizon": horizon,
            "type_contract": {
                "forecast_definition": "horizon-bound model outlook/report",
                "prediction_definition": (
                    "preregistered falsifiable prediction experiment"
                ),
                "forecast_is_prediction": False,
                "prediction_is_forecast": False,
                "request_intent_inferred_from_keywords": False,
                "silent_type_coercion_allowed": False,
                "simulation_handled_here": False,
            },
            "result": result,
            "note": normalized_note,
        }
        manifest_hash = _sha(source_manifest)
        fingerprint = _sha(
            {
                "source_manifest_sha256": manifest_hash,
                "metadata": self._metadata(),
            }
        )

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM forecast_prediction_type_decisions
                WHERE relation_id=? AND request_id=?
                """,
                (relation_id, request_id),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            if existing["decision_fingerprint"] != fingerprint:
                raise ValueError(
                    ERROR
                    + ": request_id already has a different frozen "
                    + "type decision"
                )
            verification = self.verify_decision(
                existing["decision_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing type decision failed readback verification"
                )
            existing["verification"] = verification
            existing["deduplicated"] = True
            return existing

        decision_id = "forecast-prediction-type-" + uuid.uuid4().hex
        created_at = datetime.now().astimezone().isoformat()
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO forecast_prediction_type_decisions(
                    decision_id,relation_id,request_id,request_intent,
                    canonical_type,subtype,forecast_horizon,target_schema,
                    target_route,target_source_capability,result_json,
                    source_manifest_json,source_manifest_sha256,
                    decision_fingerprint,note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    decision_id,
                    relation_id,
                    request_id,
                    intent,
                    target["canonical_type"],
                    target["subtype"],
                    horizon,
                    target["target_schema"],
                    target["target_route"],
                    target["source_capability"],
                    _json(result),
                    _json(source_manifest),
                    manifest_hash,
                    fingerprint,
                    normalized_note,
                    created_at,
                ),
            )
            self.store._audit(
                con,
                relation_id,
                "FORECAST_PREDICTION_TYPE_CLASSIFIED_CAP194",
                "forecast_prediction_type_decision",
                decision_id,
                actor=actor,
                payload={
                    "request_id": request_id,
                    "request_intent": intent,
                    "canonical_type": target["canonical_type"],
                    "subtype": target["subtype"],
                    "forecast_horizon": horizon,
                    "target_source_capability": target[
                        "source_capability"
                    ],
                    "keyword_inference_used": False,
                    "silent_type_coercion_used": False,
                    "simulation_firewall_applied": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM forecast_prediction_type_decisions
                WHERE decision_id=?
                """,
                (decision_id,),
            ).fetchone()
        item = self._item(row)
        item["deduplicated"] = False
        item["verification"] = self.verify_decision(decision_id)
        return item

    def latest_decision(
        self,
        relation_id: str,
        *,
        request_intent: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_decisions(
            relation_id,
            request_intent=request_intent,
            limit=1,
        )
        return items[0] if items else None

    def list_decisions(
        self,
        relation_id: str,
        *,
        request_intent: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(500, int(limit)))
        normalized_intent = None
        if request_intent is not None:
            normalized_intent = self._intent(request_intent)
        sql = """
            SELECT * FROM forecast_prediction_type_decisions
            WHERE relation_id=?
        """
        params: list[Any] = [relation_id]
        if normalized_intent is not None:
            sql += " AND request_intent=?"
            params.append(normalized_intent)
        sql += " ORDER BY created_at DESC,decision_id DESC LIMIT ?"
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]

    def verify_decision(self, decision_id: str) -> dict[str, Any]:
        decision_id = self._clean(decision_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM forecast_prediction_type_decisions
                WHERE decision_id=?
                """,
                (decision_id,),
            ).fetchone()
        if row is None:
            raise KeyError(decision_id)
        item = self._item(row)
        errors: list[str] = []
        manifest = item["source_manifest"]
        result = manifest.get("result") or {}
        checks = {
            "relation_id_mismatch": (
                item["relation_id"],
                manifest.get("relation_id"),
            ),
            "request_id_mismatch": (
                item["request_id"],
                manifest.get("request_id"),
            ),
            "request_intent_mismatch": (
                item["request_intent"],
                manifest.get("request_intent"),
            ),
            "canonical_type_mismatch": (
                item["canonical_type"],
                result.get("canonical_type"),
            ),
            "subtype_mismatch": (
                item["subtype"],
                result.get("subtype"),
            ),
            "forecast_horizon_mismatch": (
                item["forecast_horizon"],
                result.get("forecast_horizon"),
            ),
            "target_schema_mismatch": (
                item["target_schema"],
                result.get("target_schema"),
            ),
            "target_route_mismatch": (
                item["target_route"],
                result.get("target_route"),
            ),
            "target_source_capability_mismatch": (
                item["target_source_capability"],
                result.get("target_source_capability"),
            ),
            "result_mismatch": (
                item["result"],
                result,
            ),
            "note_mismatch": (
                item["note"],
                manifest.get("note"),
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
        if expected_fingerprint != item["decision_fingerprint"]:
            errors.append("decision_fingerprint_mismatch")
        if item["canonical_type"] == "FORECAST":
            expected = FORECAST_HORIZONS.get(
                item["forecast_horizon"] or ""
            )
            if expected is None:
                errors.append("invalid_forecast_horizon")
            elif (
                item["subtype"] != expected["subtype"]
                or item["target_schema"] != expected["target_schema"]
                or item["target_route"] != expected["target_route"]
                or item["target_source_capability"]
                != expected["source_capability"]
            ):
                errors.append("forecast_route_contract_mismatch")
        elif item["canonical_type"] == "PREDICTION":
            if item["forecast_horizon"] is not None:
                errors.append("prediction_has_forecast_horizon")
            if (
                item["subtype"] != PREDICTION_TARGET["subtype"]
                or item["target_schema"]
                != PREDICTION_TARGET["target_schema"]
                or item["target_route"]
                != PREDICTION_TARGET["target_route"]
                or item["target_source_capability"]
                != PREDICTION_TARGET["source_capability"]
            ):
                errors.append("prediction_route_contract_mismatch")
        else:
            errors.append("unsupported_canonical_type")
        return {
            "ok": not errors,
            "schema": SCHEMA,
            "decision_id": decision_id,
            "errors": errors,
        }
