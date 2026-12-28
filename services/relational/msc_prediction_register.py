"""CAP-191 immutable naturalistic prediction register.

CAP-191 preregisters a claim against an evidence cutoff with explicit hit and
miss falsifiers. Registration is append-only model state. It is not observed
relationship evidence, does not score outcomes, and cannot mutate live state.
CAP-192 owns outcome scoring.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any


SCHEMA = "MSC-PREDICTION-REGISTER-1.0"
ERROR = "MSC-PREDICTION-REGISTER-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"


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


class PredictionRegisterEngine:
    """Persist immutable CAP-191 preregistration receipts only."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS prediction_register_entries (
                    entry_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    claim_text TEXT NOT NULL,
                    evidence_cutoff TEXT NOT NULL,
                    observation_window TEXT,
                    hit_conditions_json TEXT NOT NULL,
                    miss_conditions_json TEXT NOT NULL,
                    confidence REAL,
                    naturalistic_only INTEGER NOT NULL,
                    source_ref TEXT,
                    model_epoch TEXT NOT NULL,
                    basis_event_ids_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    entry_fingerprint TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    UNIQUE(relation_id,code)
                );
                CREATE INDEX IF NOT EXISTS idx_prediction_register_scope
                    ON prediction_register_entries(
                        relation_id,created_at DESC,code
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _conditions(
        cls,
        raw: Any,
        *,
        field: str,
    ) -> list[Any]:
        if not isinstance(raw, list) or not raw:
            raise ValueError(ERROR + f": {field} must be a non-empty list")
        values: list[Any] = []
        for value in raw:
            if isinstance(value, str):
                clean = value.strip()
                if not clean:
                    continue
                values.append(clean[:4000])
            elif value is not None:
                values.append(value)
        if not values:
            raise ValueError(ERROR + f": {field} must be a non-empty list")
        return values[:100]

    @staticmethod
    def _confidence(raw: Any) -> float | None:
        if raw is None:
            return None
        if (
            isinstance(raw, bool)
            or not isinstance(raw, (int, float))
            or not 0.0 <= float(raw) <= 1.0
        ):
            raise ValueError(
                ERROR + ": confidence must be 0..1 or null"
            )
        return float(raw)

    def _basis_ids(
        self,
        relation_id: str,
        raw: Any,
        *,
        evidence_cutoff: str,
    ) -> list[str]:
        if raw is None:
            return []
        if not isinstance(raw, list):
            raise ValueError(ERROR + ": basis_event_ids must be a list")
        ids = sorted(
            {
                self._clean(value, 300)
                for value in raw
                if self._clean(value, 300)
            }
        )
        if not ids:
            return []
        placeholders = ",".join("?" for _ in ids)
        cutoff = _aware_instant(evidence_cutoff, "evidence_cutoff")
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT event_id,available_to_engine_at
                FROM evidence_events
                WHERE relation_id=? AND event_id IN ({placeholders})
                """,
                (relation_id, *ids),
            ).fetchall()
        if len(rows) != len(ids):
            raise ValueError(
                ERROR + ": basis_event_ids contain unknown evidence"
            )
        for row in rows:
            available = _aware_instant(
                row["available_to_engine_at"],
                "available_to_engine_at",
            )
            if available > cutoff:
                raise ValueError(
                    ERROR
                    + ": prediction basis includes evidence unavailable "
                    + "at evidence_cutoff"
                )
        return ids

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-191",
            "audit_unit": "LT-AUDIT-MIG-191",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": [
                "Learning_Thor_Prediction_Register_2026-09-17.md"
            ],
            "owner": "Forecast/Prediction Experiment",
            "work_type": "FORECAST/STATE STORE",
            "migration_destination": "MSC Relational Prediction/Forecast",
            "input_contract": "CLAIM_PLUS_CUTOFF_PLUS_FALSIFIER",
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "prediction_output_is_observation": False,
            "prediction_output_moves_formal_state": False,
            "downstream_presentation_can_redefine_prediction": False,
            "naturalistic_only": True,
            "manufactured_behavior_allowed": False,
            "append_only_definition": True,
            "numeric_confidence_required": False,
            "numeric_confidence_invented_when_absent": False,
            "cap_192_scoring_implemented_here": False,
            "cap_193_forecast_error_learning_implemented_here": False,
            "cap_194_type_separation_implemented_here": False,
            "cap_195_simulation_firewall_implemented_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _result() -> dict[str, Any]:
        return {
            "state": "OPEN",
            "resolution_class": "UNSCORED",
            "registered": True,
            "definition_frozen": True,
            "append_only": True,
            "naturalistic_only": True,
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "prediction_output_is_observation": False,
            "prediction_output_moves_formal_state": False,
            "prediction_output_mutates_source_state": False,
            "prediction_output_mutates_live_state": False,
            "prediction_output_mutates_counterpart_state": False,
            "prediction_output_mutates_relationship_state": False,
            "prediction_output_mutates_relationship_wall": False,
            "prediction_output_mutates_gates": False,
            "prediction_output_mutates_consent": False,
            "prediction_output_executes_behavior": False,
            "manufactured_behavior_allowed": False,
            "outcome_scored": False,
        }

    def _item(self, row: Any) -> dict[str, Any]:
        item = dict(row)
        item["naturalistic_only"] = bool(item["naturalistic_only"])
        item["hit_conditions"] = json.loads(
            item.pop("hit_conditions_json")
        )
        item["miss_conditions"] = json.loads(
            item.pop("miss_conditions_json")
        )
        item["basis_event_ids"] = json.loads(
            item.pop("basis_event_ids_json")
        )
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["schema"] = SCHEMA
        item["owner"] = "Forecast/Prediction Experiment"
        item["result"] = self._result()
        item["metadata"] = self._metadata()
        item["prediction_id"] = item["entry_id"]
        item["state"] = item["result"]["state"]
        item["resolution_class"] = item["result"]["resolution_class"]
        item["prediction_output_is_observation"] = False
        item["formal_state_mutated"] = False
        item["live_state_mutated"] = False
        item["automatic_behavior_executed"] = False
        item["forecast_id"] = None
        return item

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
        confidence: float | None = None,
        naturalistic_only: bool = True,
        model_epoch: str = "epoch-1",
        source_ref: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)

        code = self._clean(code, 300)
        title = self._clean(title, 500)
        claim = self._clean(prediction_text, 12000)
        cutoff = self._clean(evidence_cutoff, 120)
        _aware_instant(cutoff, "evidence_cutoff")
        if not code:
            raise ValueError(ERROR + ": code is required")
        if not title:
            raise ValueError(ERROR + ": title is required")
        if not claim:
            raise ValueError(ERROR + ": prediction_text is required")
        if naturalistic_only is not True:
            raise ValueError(
                ERROR + ": predictions must be naturalistic-only"
            )

        hits = self._conditions(
            hit_conditions,
            field="hit_conditions",
        )
        misses = self._conditions(
            miss_conditions,
            field="miss_conditions",
        )
        normalized_confidence = self._confidence(confidence)
        basis_ids = self._basis_ids(
            relation_id,
            basis_event_ids,
            evidence_cutoff=cutoff,
        )
        window = self._clean(observation_window, 1000) or None
        epoch = self._clean(model_epoch, 200) or "epoch-1"
        normalized_source_ref = (
            self._clean(source_ref, 2000) or None
        )

        source_manifest = {
            "relation_id": relation_id,
            "code": code,
            "title": title,
            "claim": claim,
            "evidence_cutoff": cutoff,
            "observation_window": window,
            "falsifier": {
                "hit_conditions": hits,
                "miss_conditions": misses,
            },
            "confidence": normalized_confidence,
            "naturalistic_only": True,
            "source_ref": normalized_source_ref,
            "model_epoch": epoch,
            "basis_event_ids": basis_ids,
            "source_contract": {
                "input": "claim + cutoff + falsifier",
                "definition_frozen": True,
                "append_only": True,
                "outcome_scoring_owned_here": False,
                "naturalistic_observation_only": True,
                "manufactured_behavior_allowed": False,
                "prediction_output_is_observation": False,
                "prediction_output_moves_formal_state": False,
                "numeric_confidence_required": False,
                "numeric_confidence_invented_when_absent": False,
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
                SELECT * FROM prediction_register_entries
                WHERE relation_id=? AND code=?
                """,
                (relation_id, code),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            if existing["entry_fingerprint"] != fingerprint:
                raise ValueError(
                    ERROR
                    + ": prediction code already exists with different "
                    + "frozen definition"
                )
            verification = self.verify_entry(existing["entry_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing prediction failed readback verification"
                )
            existing["verification"] = verification
            existing["deduplicated"] = True
            return existing

        entry_id = "prediction-register-" + uuid.uuid4().hex
        created_at = datetime.now().astimezone().isoformat()
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO prediction_register_entries(
                    entry_id,relation_id,code,title,claim_text,
                    evidence_cutoff,observation_window,
                    hit_conditions_json,miss_conditions_json,
                    confidence,naturalistic_only,source_ref,model_epoch,
                    basis_event_ids_json,source_manifest_json,
                    source_manifest_sha256,entry_fingerprint,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    entry_id,
                    relation_id,
                    code,
                    title,
                    claim,
                    cutoff,
                    window,
                    _json(hits),
                    _json(misses),
                    normalized_confidence,
                    1,
                    normalized_source_ref,
                    epoch,
                    _json(basis_ids),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    created_at,
                ),
            )
            self.store._audit(
                con,
                relation_id,
                "PREDICTION_PREREGISTERED_CAP191",
                "prediction_register_entry",
                entry_id,
                actor=actor,
                payload={
                    "code": code,
                    "evidence_cutoff": cutoff,
                    "naturalistic_only": True,
                    "confidence_supplied":
                        normalized_confidence is not None,
                },
            )
            row = con.execute(
                """
                SELECT * FROM prediction_register_entries
                WHERE entry_id=?
                """,
                (entry_id,),
            ).fetchone()

        item = self._item(row)
        item["verification"] = self.verify_entry(entry_id)
        if not item["verification"]["ok"]:
            raise RuntimeError(
                ERROR + ": persisted prediction failed verification"
            )
        item["deduplicated"] = False
        return item

    def verify_entry(self, entry_id: str) -> dict[str, Any]:
        entry_id = self._clean(entry_id, 300)
        if not entry_id:
            raise ValueError(ERROR + ": entry_id is required")
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM prediction_register_entries
                WHERE entry_id=?
                """,
                (entry_id,),
            ).fetchone()
        if row is None:
            raise KeyError(entry_id)

        item = self._item(row)
        manifest = item["source_manifest"]
        errors: list[str] = []
        try:
            _aware_instant(
                manifest.get("evidence_cutoff"),
                "evidence_cutoff",
            )
        except (TypeError, ValueError):
            errors.append("evidence_cutoff_invalid")

        expected_columns = {
            "relation_id": manifest.get("relation_id"),
            "code": manifest.get("code"),
            "title": manifest.get("title"),
            "claim_text": manifest.get("claim"),
            "evidence_cutoff": manifest.get("evidence_cutoff"),
            "observation_window": manifest.get("observation_window"),
            "confidence": manifest.get("confidence"),
            "naturalistic_only": bool(
                manifest.get("naturalistic_only")
            ),
            "source_ref": manifest.get("source_ref"),
            "model_epoch": manifest.get("model_epoch"),
        }
        for key, expected in expected_columns.items():
            if item.get(key) != expected:
                errors.append(key + "_mismatch")
        falsifier = (
            manifest.get("falsifier")
            if isinstance(manifest.get("falsifier"), dict)
            else {}
        )
        if item["hit_conditions"] != falsifier.get("hit_conditions"):
            errors.append("hit_conditions_mismatch")
        if item["miss_conditions"] != falsifier.get("miss_conditions"):
            errors.append("miss_conditions_mismatch")
        if item["basis_event_ids"] != manifest.get("basis_event_ids"):
            errors.append("basis_event_ids_mismatch")

        expected_hash = _sha(manifest)
        expected_fingerprint = _sha(
            {
                "source_manifest_sha256": expected_hash,
                "metadata": self._metadata(),
            }
        )
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("source_manifest_sha256_mismatch")
        if item["entry_fingerprint"] != expected_fingerprint:
            errors.append("entry_fingerprint_mismatch")
        if manifest.get("source_contract") != {
            "input": "claim + cutoff + falsifier",
            "definition_frozen": True,
            "append_only": True,
            "outcome_scoring_owned_here": False,
            "naturalistic_observation_only": True,
            "manufactured_behavior_allowed": False,
            "prediction_output_is_observation": False,
            "prediction_output_moves_formal_state": False,
            "numeric_confidence_required": False,
            "numeric_confidence_invented_when_absent": False,
        }:
            errors.append("source_contract_mismatch")

        return {
            "ok": not errors,
            "entry_id": entry_id,
            "schema": SCHEMA,
            "errors": sorted(set(errors)),
        }

    def latest_entry(
        self,
        relation_id: str,
        *,
        code: str | None = None,
    ) -> dict[str, Any] | None:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        params: list[Any] = [relation_id]
        where = ["relation_id=?"]
        if code:
            where.append("code=?")
            params.append(self._clean(code, 300))
        sql = (
            "SELECT * FROM prediction_register_entries WHERE "
            + " AND ".join(where)
            + " ORDER BY created_at DESC,entry_id DESC LIMIT 1"
        )
        with self.store.connect() as con:
            row = con.execute(sql, params).fetchone()
        return self._item(row) if row is not None else None

    def list_entries(
        self,
        relation_id: str,
        *,
        code: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        params: list[Any] = [relation_id]
        where = ["relation_id=?"]
        if code:
            where.append("code=?")
            params.append(self._clean(code, 300))
        params.append(limit)
        sql = (
            "SELECT * FROM prediction_register_entries WHERE "
            + " AND ".join(where)
            + " ORDER BY created_at DESC,entry_id DESC LIMIT ?"
        )
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]
