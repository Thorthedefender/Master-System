"""CAP-196 Learning Thor calibration residual tracking.

A calibration residual is a diagnostic about sensor/model fit: observed minus
predicted. It is not source evidence about the dyad, hidden state, permission,
selection, enactment, or consent. Learning Thor also keeps calibrated
measurement uncertainty separate from authority and from later promotion.

This engine persists append-only, per-sample residual receipts. It never
invents a default tolerance, never averages unrelated dimensions, and never
turns residual magnitude into candidate staging, unfreezing, threshold motion,
wall motion, or promotion. Those actions remain owned by later calibration
transactions.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-CALIBRATION-RESIDUAL-TRACKING-1.0"
ERROR = "MSC-RC-CALIBRATION-RESIDUAL-001"
PRIMARY_AUTHORITY_LAW = "AUTH-034"
AUTHORITY_LAWS = (
    "AUTH-024",
    "AUTH-027",
    "AUTH-032",
    "AUTH-034",
    "AUTH-038",
    "AUTH-039",
)
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}
VALID_OBSERVATION_STATUS = {
    "OBSERVED",
    "MISSING",
    "CONTRADICTORY",
    "CENSORED",
}
REQUIRED_WRITE_RULES = {
    "never_overwrite_previous_version": True,
    "promote_only_after_validation": True,
    "new_source_required_for_material_motion_unless_model_bug_correction": True,
    "growth_engine_may_stage_candidate_updates": True,
    "growth_engine_may_promote_without_replay_validation": False,
}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CalibrationResidualTrackingEngine:
    """Track per-sample calibration residuals without granting motion authority."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS calibration_residual_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_lineage_id TEXT NOT NULL,
                    source_version TEXT NOT NULL,
                    semantic_schema TEXT NOT NULL,
                    source_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    comparable_sample_count INTEGER NOT NULL,
                    unknown_sample_count INTEGER NOT NULL,
                    nonzero_sample_count INTEGER NOT NULL,
                    contradiction_sample_count INTEGER NOT NULL,
                    historical_sample_count INTEGER NOT NULL,
                    sample_history_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_calibration_residuals
                    ON calibration_residual_evaluations(
                        relation_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    def _load_lineage(
        self,
        *,
        relation_id: str,
        source_lineage_id: str,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM relational_calibration_source_lineage
                WHERE lineage_id=? AND relation_id=?
                """,
                (source_lineage_id, relation_id),
            ).fetchone()
        if row is None:
            raise ValueError(
                ERROR + ": source calibration lineage does not belong to relation"
            )
        item = dict(row)
        try:
            payload = json.loads(item.pop("payload_json"))
        except Exception as exc:
            raise ValueError(
                ERROR + ": source calibration payload is invalid"
            ) from exc
        item["payload"] = payload if isinstance(payload, dict) else {}

        if item.get("source_kind") != "learning_thor_calibration_state":
            raise ValueError(
                ERROR + ": source lineage is not Learning Thor calibration state"
            )
        if item.get("semantic_schema") != "LT-RS-ACTION-SEM-0.1":
            raise ValueError(ERROR + ": unsupported action semantic schema")
        if "PROMOTED" not in str(item.get("source_status") or "").upper():
            raise ValueError(
                ERROR + ": source calibration status is not promoted"
            )
        if not bool(item.get("legacy_promoted")):
            raise ValueError(
                ERROR + ": source calibration is not promoted lineage"
            )
        if bool(item.get("runnable_profile_created")):
            raise ValueError(
                ERROR
                + ": residual tracking requires immutable source lineage, "
                "not a runnable back-solved profile"
            )

        write_rules = item["payload"].get("write_rules")
        if not isinstance(write_rules, dict):
            raise ValueError(
                ERROR + ": source calibration write_rules are missing"
            )
        for key, expected in REQUIRED_WRITE_RULES.items():
            if write_rules.get(key) is not expected:
                raise ValueError(
                    ERROR + f": source calibration write rule mismatch: {key}"
                )

        return {
            "lineage_id": item["lineage_id"],
            "relation_id": item["relation_id"],
            "version": item["version"],
            "semantic_schema": item["semantic_schema"],
            "source_status": item["source_status"],
            "source_kind": item["source_kind"],
            "source_ref": item["source_ref"],
            "source_revision_id": item["source_revision_id"],
            "source_horizon": item["source_horizon"],
            "legacy_promoted": bool(item["legacy_promoted"]),
            "runnable_profile_created": bool(item["runnable_profile_created"]),
            "write_rules": {
                key: write_rules[key]
                for key in REQUIRED_WRITE_RULES
            },
        }

    @classmethod
    def _number_or_none(cls, value: Any, field: str) -> float | None:
        if value is None:
            return None
        if isinstance(value, bool):
            raise ValueError(ERROR + f": {field} must be numeric or null")
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                ERROR + f": {field} must be numeric or null"
            ) from exc
        if not math.isfinite(number):
            raise ValueError(ERROR + f": {field} must be finite")
        return number

    @classmethod
    def _normalize_sample(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every residual sample must be an object")
        sample_id = cls._clean(raw.get("sample_id"), 300)
        metric_key = cls._clean(raw.get("metric_key"), 200)
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        runtime_eligible = raw.get("runtime_eligible")
        if not all((sample_id, metric_key, source_ref, source_horizon)):
            raise ValueError(
                ERROR + ": sample identity, metric, and provenance are required"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": sample source_tier is unsupported")
        if not isinstance(runtime_eligible, bool):
            raise ValueError(
                ERROR + ": sample runtime_eligible must be boolean"
            )

        predicted = cls._number_or_none(raw.get("predicted"), "predicted")
        observed = cls._number_or_none(raw.get("observed"), "observed")
        tolerance = cls._number_or_none(
            raw.get("declared_tolerance"),
            "declared_tolerance",
        )
        if tolerance is not None and tolerance < 0:
            raise ValueError(
                ERROR + ": declared_tolerance cannot be negative"
            )

        observation_status = cls._clean(
            raw.get("observation_status"),
            40,
        ).upper()
        if not observation_status:
            observation_status = (
                "OBSERVED"
                if predicted is not None and observed is not None
                else "MISSING"
            )
        if observation_status not in VALID_OBSERVATION_STATUS:
            raise ValueError(
                ERROR + ": sample observation_status is unsupported"
            )
        if observation_status in {"OBSERVED", "CONTRADICTORY"}:
            if predicted is None or observed is None:
                raise ValueError(
                    ERROR
                    + ": observed/contradictory sample requires predicted and observed"
                )
        if observation_status == "MISSING":
            if predicted is not None and observed is not None:
                raise ValueError(
                    ERROR
                    + ": MISSING sample must retain at least one missing value"
                )

        return {
            "sample_id": sample_id,
            "metric_key": metric_key,
            "predicted": predicted,
            "observed": observed,
            "declared_tolerance": tolerance,
            "observation_status": observation_status,
            "source_ref": source_ref,
            "source_horizon": source_horizon,
            "source_tier": source_tier,
            "runtime_eligible": runtime_eligible,
        }

    @classmethod
    def _normalize_history(cls, value: Any) -> list[dict[str, Any]]:
        if value is None:
            value = []
        if not isinstance(value, list):
            raise ValueError(ERROR + ": sample_history must be a list")
        by_id: dict[str, dict[str, Any]] = {}
        for raw in value:
            item = cls._normalize_sample(raw)
            prior = by_id.get(item["sample_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(
                        ERROR + ": conflicting duplicate sample_id"
                    )
                continue
            by_id[item["sample_id"]] = item
        return sorted(
            by_id.values(),
            key=lambda item: (
                item["source_horizon"],
                item["metric_key"],
                item["sample_id"],
            ),
        )

    @staticmethod
    def _sample_result(sample: dict[str, Any]) -> dict[str, Any]:
        comparable = sample["observation_status"] in {
            "OBSERVED",
            "CONTRADICTORY",
        }
        if not comparable:
            reason = (
                "CENSORED_SOURCE"
                if sample["observation_status"] == "CENSORED"
                else "MISSING_PREDICTED_OR_OBSERVED"
            )
            return {
                "sample_id": sample["sample_id"],
                "metric_key": sample["metric_key"],
                "comparable": False,
                "residual": None,
                "residual_direction": "UNKNOWN",
                "tolerance_class": "UNKNOWN_NO_COMPARABLE_PAIR",
                "unknown_reason": reason,
                "contradictory": False,
                "runtime_eligible": sample["runtime_eligible"],
            }

        residual = float(sample["observed"] - sample["predicted"])
        if residual == 0:
            residual = 0.0
            direction = "MATCHED_PREDICTION"
        elif residual > 0:
            direction = "ABOVE_PREDICTION"
        else:
            direction = "BELOW_PREDICTION"

        tolerance = sample["declared_tolerance"]
        if tolerance is None:
            tolerance_class = "UNCLASSIFIED_NO_DECLARED_TOLERANCE"
        elif abs(residual) <= tolerance:
            tolerance_class = "WITHIN_DECLARED_TOLERANCE"
        else:
            tolerance_class = "OUTSIDE_DECLARED_TOLERANCE"

        return {
            "sample_id": sample["sample_id"],
            "metric_key": sample["metric_key"],
            "comparable": True,
            "residual": residual,
            "residual_direction": direction,
            "tolerance_class": tolerance_class,
            "unknown_reason": None,
            "contradictory": (
                sample["observation_status"] == "CONTRADICTORY"
            ),
            "runtime_eligible": sample["runtime_eligible"],
        }

    @classmethod
    def _decision(
        cls,
        samples: list[dict[str, Any]],
    ) -> dict[str, Any]:
        results = [cls._sample_result(sample) for sample in samples]
        comparable = [item for item in results if item["comparable"]]
        live_comparable = [
            item
            for item in comparable
            if item["runtime_eligible"]
        ]
        unknown_live = [
            item
            for item in results
            if not item["comparable"] and item["runtime_eligible"]
        ]
        live_contradictions = [
            item
            for item in live_comparable
            if item["contradictory"]
        ]

        if not samples:
            result_state = "UNKNOWN_NO_RESIDUAL_SAMPLES"
            status = "UNKNOWN_NO_DATA"
        elif not comparable:
            result_state = "UNKNOWN_NO_COMPARABLE_PAIRS"
            status = "UNKNOWN_NO_DATA"
        elif not live_comparable:
            result_state = "HISTORICAL_RESIDUAL_RECEIPT_ONLY"
            status = "HISTORICAL_ONLY"
        elif live_contradictions:
            result_state = "RESIDUALS_TRACKED_WITH_CONTRADICTIONS"
            status = "TRACKED_CONTRADICTIONS_PRESERVED"
        elif unknown_live:
            result_state = "RESIDUALS_TRACKED_WITH_UNKNOWN_SAMPLES"
            status = "TRACKED_PARTIAL"
        elif any(item["residual"] != 0 for item in live_comparable):
            result_state = "RESIDUALS_TRACKED_NONZERO"
            status = "TRACKED"
        else:
            result_state = "RESIDUALS_TRACKED_ZERO_ONLY"
            status = "TRACKED"

        return {
            "result_state": result_state,
            "status": status,
            "sample_results": results,
            "comparable_sample_count": len(comparable),
            "unknown_sample_count": len(
                [item for item in results if not item["comparable"]]
            ),
            "nonzero_sample_count": len(
                [
                    item
                    for item in comparable
                    if item["residual"] != 0
                ]
            ),
            "contradiction_sample_count": len(
                [item for item in results if item["contradictory"]]
            ),
            "historical_sample_count": len(
                [
                    item
                    for item in results
                    if not item["runtime_eligible"]
                ]
            ),
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-196",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": "GE_Calibration_State.json",
            "work_type": "CALIBRATION",
            "owner": "Calibration/Residual Model",
            "foundation_transactions": [10],
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "output_source_tier": "tier3",
            "residual_definition": "observed_minus_predicted",
            "residual_is_sensor_diagnostic": True,
            "residual_is_dyad_judgment": False,
            "residual_is_source_observation": False,
            "residual_is_permission_uncertainty": False,
            "residual_implies_hidden_state": False,
            "residual_implies_selection": False,
            "residual_implies_enactment": False,
            "residual_implies_consent": False,
            "default_tolerance_invented": False,
            "cross_dimension_average_invented": False,
            "contradictions_preserved": True,
            "missing_values_become_zero": False,
            "derived_output_can_upgrade_source_tier": False,
            "residual_magnitude_can_unfreeze_calibration": False,
            "residual_magnitude_can_promote_calibration": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_center": False,
            "evaluation_mutates_thresholds": False,
            "evaluation_mutates_calibration_overlay": False,
            "evaluation_promotes_calibration_profile": False,
            "evaluation_stages_candidate": False,
            "historical_residual_self_promotes_live": False,
            "cap_137_freeze_policy_implemented_here": False,
            "cap_138_center_hold_implemented_here": False,
            "cap_139_confidence_strengthening_implemented_here": False,
            "cap_197_candidate_staging_implemented_here": False,
            "cap_198_historical_replay_validation_implemented_here": False,
            "cap_199_append_only_promotion_implemented_here": False,
        }

    @staticmethod
    def _source_hash(
        source_manifest: dict[str, Any],
        result: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest": source_manifest,
                    "result": result,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _fingerprint(
        source_hash: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_hash,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["sample_history"] = json.loads(
            item.pop("sample_history_json")
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Calibration/Residual Model"
        item["source_evidence_mutated"] = False
        item["wall_mutated"] = False
        item["center_mutated"] = False
        item["thresholds_mutated"] = False
        item["candidate_staged"] = False
        item["profile_promoted"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        source_lineage_id: str,
        sample_history: list[dict[str, Any]],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        source_lineage_id = self._clean(source_lineage_id, 300)
        if not relation_id or not source_lineage_id:
            raise ValueError(
                ERROR + ": relation_id and source_lineage_id are required"
            )

        lineage = self._load_lineage(
            relation_id=relation_id,
            source_lineage_id=source_lineage_id,
        )
        samples = self._normalize_history(sample_history)
        decision = self._decision(samples)
        metadata = self._metadata()
        result = {
            **decision,
            "cross_dimension_aggregate": None,
            "default_tolerance": None,
            "candidate_staging_performed": False,
            "freeze_policy_changed": False,
            "center_motion_performed": False,
            "threshold_motion_performed": False,
            "wall_motion_performed": False,
            "promotion_performed": False,
            "source_observation_created": False,
        }
        source_manifest = {
            "calibration_lineage": lineage,
            "sample_history": samples,
            "source_contract": {
                "residual_definition": "observed_minus_predicted",
                "residual_is_sensor_diagnostic_not_dyad_judgment": True,
                "calibration_uncertainty_is_not_permission_uncertainty": True,
                "diagnostic_center_is_not_formal_selection": True,
                "observed_morphology_is_not_hidden_state_certainty": True,
                "never_overwrite_previous_version": True,
                "promote_only_after_validation": True,
                "new_source_required_for_material_motion_unless_model_bug_correction": True,
                "growth_engine_may_stage_candidate_updates": True,
                "growth_engine_may_promote_without_replay_validation": False,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM calibration_residual_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-cal-residual-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO calibration_residual_evaluations(
                    evaluation_id,relation_id,source_lineage_id,
                    source_version,semantic_schema,source_horizon,
                    result_state,status,comparable_sample_count,
                    unknown_sample_count,nonzero_sample_count,
                    contradiction_sample_count,historical_sample_count,
                    sample_history_json,result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    source_lineage_id,
                    lineage["version"],
                    lineage["semantic_schema"],
                    lineage["source_horizon"],
                    decision["result_state"],
                    decision["status"],
                    decision["comparable_sample_count"],
                    decision["unknown_sample_count"],
                    decision["nonzero_sample_count"],
                    decision["contradiction_sample_count"],
                    decision["historical_sample_count"],
                    _json(samples),
                    _json(result),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    _now(),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM calibration_residual_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        item["deduplicated"] = False
        return item

    def list_evaluations(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM calibration_residual_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        return [self._item(row) for row in rows]

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM calibration_residual_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        errors: list[str] = []
        manifest = item["source_manifest"]
        lineage = manifest.get("calibration_lineage")
        samples = manifest.get("sample_history")
        source_contract = manifest.get("source_contract")

        if not isinstance(lineage, dict):
            errors.append("calibration_lineage_not_object")
            lineage = {}
        if not isinstance(samples, list):
            errors.append("sample_history_not_list")
            samples = []
        if not isinstance(source_contract, dict):
            errors.append("source_contract_not_object")
            source_contract = {}

        if lineage.get("lineage_id") != item["source_lineage_id"]:
            errors.append("source_lineage_id_mismatch")
        if lineage.get("relation_id") != item["relation_id"]:
            errors.append("source_relation_mismatch")
        if lineage.get("version") != item["source_version"]:
            errors.append("source_version_mismatch")
        if lineage.get("semantic_schema") != item["semantic_schema"]:
            errors.append("semantic_schema_mismatch")
        if lineage.get("source_horizon") != item["source_horizon"]:
            errors.append("source_horizon_mismatch")
        if lineage.get("write_rules") != REQUIRED_WRITE_RULES:
            errors.append("write_rules_mismatch")
        if item["sample_history"] != samples:
            errors.append("sample_history_mismatch")

        expected_decision = self._decision(samples)
        expected_result = {
            **expected_decision,
            "cross_dimension_aggregate": None,
            "default_tolerance": None,
            "candidate_staging_performed": False,
            "freeze_policy_changed": False,
            "center_motion_performed": False,
            "threshold_motion_performed": False,
            "wall_motion_performed": False,
            "promotion_performed": False,
            "source_observation_created": False,
        }
        if item["result"] != expected_result:
            errors.append("result_payload_mismatch")
        if expected_decision["result_state"] != item["result_state"]:
            errors.append("result_state_mismatch")
        if expected_decision["status"] != item["status"]:
            errors.append("status_mismatch")
        for key in (
            "comparable_sample_count",
            "unknown_sample_count",
            "nonzero_sample_count",
            "contradiction_sample_count",
            "historical_sample_count",
        ):
            if expected_decision[key] != item[key]:
                errors.append(key + "_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        if not source_contract.get(
            "residual_is_sensor_diagnostic_not_dyad_judgment"
        ):
            errors.append("sensor_diagnostic_contract_missing")

        expected_hash = self._source_hash(manifest, expected_result)
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            expected_hash,
            self._metadata(),
        )
        if expected_fingerprint != item["evaluation_fingerprint"]:
            errors.append("evaluation_fingerprint_mismatch")

        return {
            "ok": not errors,
            "evaluation_id": evaluation_id,
            "schema": SCHEMA,
            "errors": errors,
        }
