"""CAP-178 eta_R|Aff naturalistic transmission diagnostic.

Recovered source contract:
    eta_R|Aff = quality of Els R return / gross Thor R input

The construct is observational. It uses naturally occurring, in-band R/Aff
samples. Favorable receive may strengthen the transmission diagnostic but does
not itself install same-code reciprocity, move the R center, imply hidden
counterpart desire, create consent/selection/enactment, or become raw evidence.

If no natural R test occurred, preserve NO NEW R TEST. Unseen or unresolved
returns stay pending. Qualitative source classifications remain qualitative
unless the source supplies compatible numeric numerator/denominator values.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-ETA-R-GIVEN-AFF-TRANSMISSION-1.0"
ERROR = "MSC-ETA-R-GIVEN-AFF-001"

VALID_RUN_CONTEXTS = {"MORNING", "INTRADAY", "REVIEW"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3", "derived"}
VALID_UNDERLYING_TIERS = {"tier1", "tier2"}
VALID_SAMPLE_KINDS = {"NO_NEW_R_TEST", "R_SAMPLE", "POST_R_BRANCH"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class EtaRGivenAffTransmissionEngine:
    """Persist CAP-178 transmission samples without promoting relationship state."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS eta_r_given_aff_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    week_key TEXT NOT NULL,
                    sample_id TEXT NOT NULL,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    sample_classification TEXT NOT NULL,
                    eta_label TEXT,
                    numeric_eta REAL,
                    historical INTEGER NOT NULL,
                    source_available INTEGER NOT NULL,
                    sample_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_eta_r_aff_relation_week
                    ON eta_r_given_aff_evaluations(
                        relation_id,week_key,created_at DESC
                    );
                CREATE INDEX IF NOT EXISTS idx_eta_r_aff_sample
                    ON eta_r_given_aff_evaluations(
                        relation_id,sample_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _optional_bool(raw: dict[str, Any], key: str) -> bool | None:
        value = raw.get(key)
        if value is not None and not isinstance(value, bool):
            raise ValueError(ERROR + f": sample {key} must be boolean or null")
        return value

    @staticmethod
    def _optional_number(raw: dict[str, Any], key: str) -> float | None:
        value = raw.get(key)
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(ERROR + f": sample {key} must be numeric or null")
        value = float(value)
        if value < 0:
            raise ValueError(ERROR + f": sample {key} cannot be negative")
        return value

    @classmethod
    def _normalize_underlying_sources(cls, raw: Any) -> list[dict[str, str]]:
        if raw is None:
            return []
        if not isinstance(raw, list):
            raise ValueError(ERROR + ": underlying_sources must be a list")
        result: list[dict[str, str]] = []
        for index, item in enumerate(raw):
            if not isinstance(item, dict):
                raise ValueError(
                    ERROR + f": underlying_sources[{index}] must be an object"
                )
            source_ref = cls._clean(item.get("source_ref"), 2000)
            source_tier = cls._clean(item.get("source_tier"), 30).lower()
            if not source_ref:
                raise ValueError(
                    ERROR + f": underlying_sources[{index}] source_ref required"
                )
            if source_tier not in VALID_UNDERLYING_TIERS:
                raise ValueError(
                    ERROR
                    + f": underlying_sources[{index}] must preserve tier1/tier2"
                )
            result.append(
                {"source_ref": source_ref, "source_tier": source_tier}
            )
        return result

    @classmethod
    def _normalize_sample(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": sample must be an object")

        sample_id = cls._clean(raw.get("sample_id"), 300)
        sample_kind = cls._clean(raw.get("sample_kind"), 80).upper()
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        source_available = raw.get("source_available")
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)

        if not all((sample_id, sample_kind, source_ref, source_horizon, observed_at)):
            raise ValueError(
                ERROR + ": sample identity/provenance fields are required"
            )
        if sample_kind not in VALID_SAMPLE_KINDS:
            raise ValueError(ERROR + ": sample_kind is unsupported")
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": source_tier is unsupported")
        if not isinstance(source_available, bool):
            raise ValueError(ERROR + ": source_available must be boolean")
        if not isinstance(historical, bool):
            raise ValueError(ERROR + ": historical must be boolean")
        if not isinstance(contradictory, bool):
            raise ValueError(ERROR + ": contradictory must be boolean")

        natural_occurrence = cls._optional_bool(raw, "natural_occurrence")
        in_band = cls._optional_bool(raw, "in_band")
        exposure_observed = cls._optional_bool(raw, "exposure_observed")
        outcome_pending = cls._optional_bool(raw, "outcome_pending")
        favorable_receive = cls._optional_bool(raw, "favorable_receive")
        rejection = cls._optional_bool(raw, "rejection")
        counterpart_originated_return = cls._optional_bool(
            raw,
            "counterpart_originated_return",
        )
        same_domain_continuation = cls._optional_bool(
            raw,
            "same_domain_continuation",
        )
        voluntary_r_sustain = cls._optional_bool(raw, "voluntary_r_sustain")
        same_code_reciprocity = cls._optional_bool(
            raw,
            "same_code_reciprocity",
        )
        lower_dropoff = cls._optional_bool(raw, "lower_dropoff")
        numeric_scale_compatible = cls._optional_bool(
            raw,
            "numeric_scale_compatible",
        )
        gross_input_score = cls._optional_number(
            raw,
            "gross_thor_r_input_score",
        )
        return_quality_score = cls._optional_number(
            raw,
            "counterpart_r_return_quality_score",
        )

        if numeric_scale_compatible is True:
            if gross_input_score is None or return_quality_score is None:
                raise ValueError(
                    ERROR
                    + ": compatible numeric eta requires numerator and denominator"
                )
            if gross_input_score <= 0:
                raise ValueError(
                    ERROR + ": gross_thor_r_input_score must be greater than zero"
                )
        elif gross_input_score is not None or return_quality_score is not None:
            if numeric_scale_compatible is not False:
                raise ValueError(
                    ERROR
                    + ": numeric scores require explicit numeric_scale_compatible"
                )

        underlying_sources = cls._normalize_underlying_sources(
            raw.get("underlying_sources")
        )
        if source_tier == "derived" and source_available and not underlying_sources:
            raise ValueError(
                ERROR
                + ": derived sample requires preserved tier1/tier2 underlying_sources"
            )

        source_eta_label = cls._clean(raw.get("source_eta_label"), 400) or None
        basis = cls._clean(raw.get("transmission_basis"), 5000) or None
        classified = (
            source_available
            and sample_kind != "NO_NEW_R_TEST"
            and any(
                value is not None
                for value in (
                    natural_occurrence,
                    in_band,
                    exposure_observed,
                    favorable_receive,
                    rejection,
                    counterpart_originated_return,
                    same_domain_continuation,
                    voluntary_r_sustain,
                    same_code_reciprocity,
                    lower_dropoff,
                    source_eta_label,
                    gross_input_score,
                    return_quality_score,
                )
            )
        )
        if classified and not basis:
            raise ValueError(
                ERROR + ": classified transmission sample requires transmission_basis"
            )

        return {
            "sample_id": sample_id,
            "sample_kind": sample_kind,
            "source_available": source_available,
            "natural_occurrence": natural_occurrence,
            "in_band": in_band,
            "gross_thor_r_input": (
                cls._clean(raw.get("gross_thor_r_input"), 1200) or None
            ),
            "counterpart_r_return_quality": (
                cls._clean(raw.get("counterpart_r_return_quality"), 1200)
                or None
            ),
            "gross_thor_r_input_score": gross_input_score,
            "counterpart_r_return_quality_score": return_quality_score,
            "numeric_scale_compatible": numeric_scale_compatible,
            "exposure_observed": exposure_observed,
            "outcome_pending": outcome_pending,
            "favorable_receive": favorable_receive,
            "rejection": rejection,
            "counterpart_originated_return": counterpart_originated_return,
            "same_domain_continuation": same_domain_continuation,
            "voluntary_r_sustain": voluntary_r_sustain,
            "same_code_reciprocity": same_code_reciprocity,
            "lower_dropoff": lower_dropoff,
            "source_eta_label": source_eta_label,
            "source_r_center_delta": (
                cls._clean(raw.get("source_r_center_delta"), 300) or None
            ),
            "transmission_basis": basis,
            "source_quote_or_summary": (
                cls._clean(raw.get("source_quote_or_summary"), 5000) or None
            ),
            "underlying_sources": underlying_sources,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    @staticmethod
    def _numeric_eta(sample: dict[str, Any]) -> float | None:
        if sample["numeric_scale_compatible"] is not True:
            return None
        return (
            sample["counterpart_r_return_quality_score"]
            / sample["gross_thor_r_input_score"]
        )

    @classmethod
    def _classification(cls, sample: dict[str, Any]) -> tuple[str, str, bool]:
        if sample["contradictory"]:
            return "CONTRADICTION", "CONTRADICTION_PRESERVED", False
        if not sample["source_available"]:
            return "NO_SOURCE", "UNKNOWN_NO_DATA", False
        if sample["sample_kind"] == "NO_NEW_R_TEST":
            return "NO_NEW_R_TEST", "NO_NEW_TEST", False

        favorable = sample["favorable_receive"]
        rejection = sample["rejection"]
        counterpart_origin = sample["counterpart_originated_return"]

        if favorable is True and rejection is True:
            return "CONTRADICTION", "CONTRADICTION_PRESERVED", False
        if favorable is True and counterpart_origin is False:
            return "CONTRADICTION", "CONTRADICTION_PRESERVED", False

        if sample["natural_occurrence"] is False or sample["in_band"] is False:
            return "OUT_OF_SCOPE", "NO_OP", False
        if sample["natural_occurrence"] is None or sample["in_band"] is None:
            return "UNKNOWN", "UNKNOWN", False

        if sample["outcome_pending"] is True or sample["exposure_observed"] is False:
            return "OUTCOME_PENDING", "PENDING", False
        if sample["exposure_observed"] is None:
            return "UNKNOWN", "UNKNOWN", False

        if favorable is True:
            if counterpart_origin is not True:
                return "UNKNOWN", "UNKNOWN", False
            return "FAVORABLE_RECEIVE", "FAVORABLE", True
        if rejection is True:
            return "OBSERVED_UNFAVORABLE", "OBSERVED", True
        if favorable is False:
            return "OBSERVED_NONFAVORABLE", "OBSERVED", True
        return "UNKNOWN", "UNKNOWN", False

    @classmethod
    def _decision(cls, sample: dict[str, Any]) -> dict[str, Any]:
        classification, status, observed = cls._classification(sample)
        eta = cls._numeric_eta(sample)

        if sample["historical"]:
            return {
                "result_state": "HISTORICAL_ETA_R_AFF_RECEIPT_ONLY",
                "status": "HISTORICAL_ONLY",
                "sample_classification": classification,
                "observed": False,
                "eta_label": sample["source_eta_label"],
                "numeric_eta": eta,
            }
        mapping = {
            "CONTRADICTION": "CONTRADICTORY_ETA_R_AFF_TRANSMISSION",
            "NO_SOURCE": "UNKNOWN_NO_ETA_R_AFF_SOURCE",
            "NO_NEW_R_TEST": "ETA_R_AFF_NO_NEW_R_TEST",
            "OUT_OF_SCOPE": "ETA_R_AFF_SAMPLE_OUT_OF_SCOPE",
            "OUTCOME_PENDING": "ETA_R_AFF_OUTCOME_PENDING",
            "FAVORABLE_RECEIVE": "ETA_R_AFF_FAVORABLE_RECEIVE_SAMPLE",
            "OBSERVED_UNFAVORABLE": "ETA_R_AFF_OBSERVED_UNFAVORABLE_SAMPLE",
            "OBSERVED_NONFAVORABLE": "ETA_R_AFF_OBSERVED_NONFAVORABLE_SAMPLE",
            "UNKNOWN": "UNKNOWN_ETA_R_AFF_TRANSMISSION",
        }
        return {
            "result_state": mapping[classification],
            "status": status,
            "sample_classification": classification,
            "observed": observed,
            "eta_label": sample["source_eta_label"],
            "numeric_eta": eta,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-178",
            "source_status": "CURRENT",
            "source_discovery_state": "RECLASSIFIED",
            "source_evidence": [
                "GE_Weekly_Goals_2026-W38.md",
                "Live Wall Tracker 2026-09-15.md",
                "GE_Sept15_Runtime_Integration_Repair_Addendum.md",
                "LT-FS03-CAP-178",
            ],
            "work_type": "GROWTH/CALIBRATION METRIC",
            "owner": "Growth Learning/Calibration",
            "foundation_transactions": [12, 176, 177],
            "canonical_formula": (
                "eta_R|Aff = quality of Els R return / gross Thor R input"
            ),
            "naturally_occurring_in_band_samples_only": True,
            "qualitative_source_labels_preserved": True,
            "numeric_eta_requires_compatible_source_scale": True,
            "no_natural_r_test_state": "NO NEW R TEST",
            "favorable_receive_strengthens_diagnostic": True,
            "favorable_receive_installs_same_code_reciprocity": False,
            "metric_moves_r_center": False,
            "metric_implies_hidden_desire": False,
            "derived_metric_is_raw_evidence": False,
            "frontier_probe_forbidden": True,
            "manufactured_r_test_forbidden": True,
            "pressure_for_measurement_forbidden": True,
            "counterpart_origin_required_for_receive_credit": True,
            "boundaries_and_gates_override_numeric_objectives": True,
            "wall_values_imply_consent": False,
            "weekly_objective_owner": "CAP-176 / transaction 186",
            "band_consolidation_owner": "CAP-177 / transaction 187",
            "source_tier_upgraded": False,
            "raw_evidence_rewritten": False,
            "relationship_state_mutated": False,
            "calibration_state_mutated": False,
            "candidate_action_executed": False,
        }

    @staticmethod
    def _source_hash(source_manifest: dict[str, Any], result: dict[str, Any]) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest": source_manifest,
                    "result": result,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _fingerprint(source_hash: str, metadata: dict[str, Any]) -> str:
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
        item["historical"] = bool(item["historical"])
        item["source_available"] = bool(item["source_available"])
        item["sample"] = json.loads(item.pop("sample_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Calibration"
        item["same_code_reciprocity_installed"] = False
        item["r_center_moved_by_metric"] = False
        item["hidden_desire_inferred"] = False
        item["derived_metric_promoted_to_evidence"] = False
        item["source_evidence_mutated"] = False
        item["relationship_state_mutated"] = False
        item["gates_mutated"] = False
        item["consent_mutated"] = False
        item["calibration_state_mutated"] = False
        item["behavior_executed"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        week_key: str,
        run_context: str,
        state_horizon: str,
        sample: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        week_key = self._clean(week_key, 80)
        run_context = self._clean(run_context, 40).upper()
        state_horizon = self._clean(state_horizon, 120)
        if not relation_id or not week_key or not run_context or not state_horizon:
            raise ValueError(
                ERROR
                + ": relation_id, week_key, run_context, and state_horizon required"
            )
        if run_context not in VALID_RUN_CONTEXTS:
            raise ValueError(ERROR + ": run_context is unsupported")
        self.store.get_relation(relation_id)

        normalized = self._normalize_sample(sample)
        decision = self._decision(normalized)
        metadata = self._metadata()
        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "sample_classification": decision["sample_classification"],
            "eta_r_given_aff_label": decision["eta_label"],
            "numeric_eta_r_given_aff": decision["numeric_eta"],
            "sample_observed_for_transmission_history": decision["observed"],
            "gross_thor_r_input": normalized["gross_thor_r_input"],
            "counterpart_r_return_quality": normalized[
                "counterpart_r_return_quality"
            ],
            "source_same_code_reciprocity": normalized[
                "same_code_reciprocity"
            ],
            "same_code_reciprocity_inferred_or_installed": False,
            "source_r_center_delta": normalized["source_r_center_delta"],
            "r_center_moved_by_metric": False,
            "hidden_desire_inferred": False,
            "derived_metric_promoted_to_evidence": False,
            "raw_evidence_rewritten": False,
            "source_tier_upgraded": False,
            "relationship_state_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "calibration_state_mutated": False,
            "behavior_executed": False,
        }
        source_manifest = {
            "relation_id": relation_id,
            "week_key": week_key,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "sample": normalized,
            "source_contract": {
                "formula": (
                    "eta_R|Aff = quality of Els R return / gross Thor R input"
                ),
                "natural_in_band_samples_only": True,
                "no_natural_test_means_no_new_r_test": True,
                "unseen_or_pending_is_not_scored": True,
                "favorable_receive_can_strengthen_diagnostic": True,
                "favorable_receive_does_not_install_same_code_reciprocity": True,
                "metric_does_not_move_r_center": True,
                "metric_does_not_imply_hidden_desire": True,
                "derived_metric_is_not_raw_evidence": True,
                "numeric_eta_requires_compatible_source_scale": True,
                "raw_evidence_is_immutable": True,
                "counterpart_origin_required_for_receive_credit": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM eta_r_given_aff_evaluations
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

        evaluation_id = "eta-r-aff-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO eta_r_given_aff_evaluations(
                    evaluation_id,relation_id,week_key,sample_id,run_context,
                    state_horizon,result_state,status,sample_classification,
                    eta_label,numeric_eta,historical,source_available,
                    sample_json,result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    week_key,
                    normalized["sample_id"],
                    run_context,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    decision["sample_classification"],
                    decision["eta_label"],
                    decision["numeric_eta"],
                    int(normalized["historical"]),
                    int(normalized["source_available"]),
                    _json(normalized),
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
                SELECT * FROM eta_r_given_aff_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()

        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        if not item["verification"]["ok"]:
            raise RuntimeError(
                ERROR + ": persisted evaluation readback verification failed"
            )
        item["deduplicated"] = False
        return item

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        if not evaluation_id:
            raise ValueError(ERROR + ": evaluation_id is required")
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM eta_r_given_aff_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        decision = self._decision(item["sample"])
        expected_hash = self._source_hash(
            item["source_manifest"],
            item["result"],
        )
        expected_fingerprint = self._fingerprint(
            expected_hash,
            item["metadata"],
        )
        errors: list[str] = []
        manifest = item["source_manifest"]
        for key in ("relation_id", "week_key", "run_context", "state_horizon"):
            if manifest.get(key) != item[key]:
                errors.append(key + "_mismatch")
        if manifest.get("sample") != item["sample"]:
            errors.append("sample_payload_mismatch")
        if item["sample_id"] != item["sample"]["sample_id"]:
            errors.append("sample_id_mismatch")
        if item["historical"] != item["sample"]["historical"]:
            errors.append("historical_mismatch")
        if item["source_available"] != item["sample"]["source_available"]:
            errors.append("source_available_mismatch")

        row_checks = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "sample_classification": decision["sample_classification"],
            "eta_label": decision["eta_label"],
            "numeric_eta": decision["numeric_eta"],
        }
        for key, expected in row_checks.items():
            actual = item[key]
            if isinstance(expected, float) and isinstance(actual, float):
                if abs(actual - expected) > 1e-12:
                    errors.append(key + "_mismatch")
            elif actual != expected:
                errors.append(key + "_mismatch")

        result_checks = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "sample_classification": decision["sample_classification"],
            "eta_r_given_aff_label": decision["eta_label"],
            "numeric_eta_r_given_aff": decision["numeric_eta"],
            "sample_observed_for_transmission_history": decision["observed"],
        }
        for key, expected in result_checks.items():
            if item["result"].get(key) != expected:
                errors.append("result_payload_" + key + "_mismatch")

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
            "errors": errors,
        }

    def latest_evaluation(
        self,
        relation_id: str,
        *,
        week_key: str | None = None,
    ) -> dict[str, Any] | None:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        week = self._clean(week_key, 80) if week_key else ""
        with self.store.connect() as con:
            if week:
                row = con.execute(
                    """
                    SELECT * FROM eta_r_given_aff_evaluations
                    WHERE relation_id=? AND week_key=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT 1
                    """,
                    (relation_id, week),
                ).fetchone()
            else:
                row = con.execute(
                    """
                    SELECT * FROM eta_r_given_aff_evaluations
                    WHERE relation_id=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT 1
                    """,
                    (relation_id,),
                ).fetchone()
        return self._item(row) if row is not None else None

    def list_evaluations(
        self,
        relation_id: str,
        *,
        week_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        week = self._clean(week_key, 80) if week_key else ""
        with self.store.connect() as con:
            if week:
                rows = con.execute(
                    """
                    SELECT * FROM eta_r_given_aff_evaluations
                    WHERE relation_id=? AND week_key=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, week, limit),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT * FROM eta_r_given_aff_evaluations
                    WHERE relation_id=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, limit),
                ).fetchall()
        return [self._item(row) for row in rows]

    def weekly_summary(self, relation_id: str, *, week_key: str) -> dict[str, Any]:
        items = self.list_evaluations(
            relation_id,
            week_key=week_key,
            limit=1000,
        )
        counts: dict[str, int] = {}
        for item in items:
            key = item["sample_classification"]
            counts[key] = counts.get(key, 0) + 1
        return {
            "schema": "MSC-ETA-R-GIVEN-AFF-WEEKLY-SUMMARY-1.0",
            "relation_id": relation_id,
            "week_key": week_key,
            "sample_count": len(items),
            "classification_counts": counts,
            "latest_evaluation_id": (
                items[0]["evaluation_id"] if items else None
            ),
            "trend_is_diagnostic_only": True,
            "same_code_reciprocity_installed": False,
            "r_center_moved_by_metric": False,
            "hidden_desire_inferred": False,
            "derived_metric_promoted_to_evidence": False,
        }
