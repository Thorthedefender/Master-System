"""CAP-165 Learning Thor suppression-vs-regulation distinction.

This engine distinguishes explicit Thor-side over-suppression evidence from an
explicit regulation pattern. It preserves qualitative source wording and never
treats low affect, calm presentation, or a stable day by themselves as proof of
regulation.

Source rule: forcing feelings near zero is an overcorrection / possible
over-suppression, not automatic regulation success. Regulation support requires
explicit evidence that feelings remain present, forced near-zero control is not
being used, and regulated behavior is observed.

Thor-side classification never mutates or infers counterpart relationship
state, gates, consent, selection, enactment, or calibration.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-THOR-SUPPRESSION-REGULATION-DISTINCTION-1.0"
ERROR = "MSC-THOR-SUPPRESSION-REGULATION-001"

VALID_SIGNAL_KINDS = {"SELF_REPORT", "BEHAVIOR"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SuppressionRegulationDistinctionEngine:
    """Persist and classify Thor-side suppression-vs-regulation evidence."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS thor_suppression_regulation_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    live_signal_count INTEGER NOT NULL,
                    historical_signal_count INTEGER NOT NULL,
                    unresolved_signal_count INTEGER NOT NULL,
                    contradictory_signal_count INTEGER NOT NULL,
                    suppression_signal_count INTEGER NOT NULL,
                    regulation_signal_count INTEGER NOT NULL,
                    signals_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_thor_suppression_regulation_relation
                    ON thor_suppression_regulation_evaluations(
                        relation_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _optional_bool(
        raw: dict[str, Any],
        key: str,
        index: int,
    ) -> bool | None:
        value = raw.get(key)
        if value is not None and not isinstance(value, bool):
            raise ValueError(
                ERROR + f": signal {index} {key} must be boolean or null"
            )
        return value

    @classmethod
    def _normalize_signal(
        cls,
        raw: Any,
        index: int,
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + f": signal {index} must be an object")

        signal_id = cls._clean(raw.get("signal_id"), 300)
        signal_kind = cls._clean(raw.get("signal_kind"), 40).upper()
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        forced_near_zero = cls._optional_bool(
            raw,
            "forced_near_zero",
            index,
        )
        feelings_present = cls._optional_bool(
            raw,
            "feelings_present",
            index,
        )
        regulated_behavior_observed = cls._optional_bool(
            raw,
            "regulated_behavior_observed",
            index,
        )
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)

        if not all(
            (
                signal_id,
                signal_kind,
                source_ref,
                source_horizon,
                observed_at,
            )
        ):
            raise ValueError(
                ERROR
                + f": signal {index} identity/provenance fields are required"
            )
        if signal_kind not in VALID_SIGNAL_KINDS:
            raise ValueError(
                ERROR + f": signal {index} signal_kind is unsupported"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(
                ERROR + f": signal {index} source_tier is unsupported"
            )
        if not isinstance(historical, bool):
            raise ValueError(
                ERROR + f": signal {index} historical must be boolean"
            )
        if not isinstance(contradictory, bool):
            raise ValueError(
                ERROR + f": signal {index} contradictory must be boolean"
            )

        return {
            "signal_id": signal_id,
            "signal_kind": signal_kind,
            "forced_near_zero": forced_near_zero,
            "feelings_present": feelings_present,
            "regulated_behavior_observed": regulated_behavior_observed,
            "affect_description": (
                cls._clean(raw.get("affect_description"), 1200) or None
            ),
            "control_description": (
                cls._clean(raw.get("control_description"), 2000) or None
            ),
            "behavior_description": (
                cls._clean(raw.get("behavior_description"), 2000) or None
            ),
            "source_quote_or_summary": (
                cls._clean(raw.get("source_quote_or_summary"), 4000) or None
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    @classmethod
    def _normalize_signals(
        cls,
        value: Any,
    ) -> list[dict[str, Any]]:
        if value is None:
            value = []
        if not isinstance(value, list):
            raise ValueError(ERROR + ": signals must be a list")

        by_id: dict[str, dict[str, Any]] = {}
        for index, raw in enumerate(value, start=1):
            item = cls._normalize_signal(raw, index)
            prior = by_id.get(item["signal_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(
                        ERROR + ": conflicting duplicate signal_id"
                    )
                continue
            by_id[item["signal_id"]] = item

        return sorted(
            by_id.values(),
            key=lambda item: (
                item["observed_at"],
                item["signal_kind"],
                item["signal_id"],
            ),
        )

    @staticmethod
    def _signal_class(item: dict[str, Any]) -> str:
        if item["forced_near_zero"] is True:
            return "POSSIBLE_OVER_SUPPRESSION"
        if (
            item["forced_near_zero"] is False
            and item["feelings_present"] is True
            and item["regulated_behavior_observed"] is True
        ):
            return "REGULATION_PATTERN_SUPPORTED"
        return "UNRESOLVED"

    @classmethod
    def _decision(
        cls,
        signals: list[dict[str, Any]],
    ) -> dict[str, Any]:
        live = [item for item in signals if not item["historical"]]
        historical = [item for item in signals if item["historical"]]
        classes = {
            item["signal_id"]: cls._signal_class(item)
            for item in signals
        }
        live_suppression = [
            item
            for item in live
            if classes[item["signal_id"]] == "POSSIBLE_OVER_SUPPRESSION"
        ]
        live_regulation = [
            item
            for item in live
            if classes[item["signal_id"]] == "REGULATION_PATTERN_SUPPORTED"
        ]
        unresolved = [
            item
            for item in signals
            if classes[item["signal_id"]] == "UNRESOLVED"
        ]
        contradictory = [
            item for item in live if item["contradictory"]
        ]
        explicit_live_conflict = bool(
            live_suppression and live_regulation
        )

        if not signals:
            result_state = "UNKNOWN_NO_SUPPRESSION_REGULATION_DATA"
            status = "UNKNOWN_NO_DATA"
        elif not live:
            result_state = (
                "HISTORICAL_SUPPRESSION_REGULATION_RECEIPT_ONLY"
            )
            status = "HISTORICAL_ONLY"
        elif contradictory or explicit_live_conflict:
            result_state = "MIXED_SUPPRESSION_AND_REGULATION_EVIDENCE"
            status = "CONTRADICTION_PRESERVED"
        elif live_suppression:
            result_state = "POSSIBLE_OVER_SUPPRESSION"
            status = "OBSERVED"
        elif live_regulation:
            result_state = "REGULATION_PATTERN_SUPPORTED"
            status = "OBSERVED"
        else:
            result_state = (
                "UNRESOLVED_SUPPRESSION_REGULATION_DISTINCTION"
            )
            status = "UNKNOWN_PARTIAL_DATA"

        return {
            "result_state": result_state,
            "status": status,
            "classes": classes,
            "live_signals": live,
            "historical_signals": historical,
            "unresolved_signals": unresolved,
            "contradictory_signals": contradictory,
            "suppression_signals": [
                item
                for item in signals
                if classes[item["signal_id"]]
                == "POSSIBLE_OVER_SUPPRESSION"
            ],
            "regulation_signals": [
                item
                for item in signals
                if classes[item["signal_id"]]
                == "REGULATION_PATTERN_SUPPORTED"
            ],
            "explicit_live_conflict": explicit_live_conflict,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-165",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": ["C09", "Sept15 EOD"],
            "work_type": "ENGINE",
            "owner": "Thor Engine/Regulation Model",
            "foundation_transactions": [12],
            "authority": "THOR_SIDE_ONLY",
            "source_input_types": ["SELF_REPORT", "BEHAVIOR"],
            "forcing_feelings_near_zero_is_success": False,
            "forced_near_zero_classification": "POSSIBLE_OVER_SUPPRESSION",
            "low_affect_alone_proves_suppression": False,
            "low_affect_alone_proves_regulation": False,
            "stable_day_alone_proves_regulation": False,
            "regulation_requires_feelings_present": True,
            "regulation_requires_no_forced_near_zero_control": True,
            "regulation_requires_regulated_behavior": True,
            "numeric_suppression_score_invented": False,
            "numeric_regulation_score_invented": False,
            "contradictions_preserved": True,
            "thor_state_equals_ellie_state": False,
            "classification_implies_counterpart_desire": False,
            "classification_implies_relationship_movement": False,
            "classification_implies_selection": False,
            "classification_implies_enactment": False,
            "classification_implies_consent": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_ellie_state": False,
            "evaluation_mutates_relationship_wall": False,
            "evaluation_mutates_gates": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "cap_163_activation_alarm_implemented_here": False,
            "cap_164_regulation_state_implemented_here": False,
            "cap_166_recovery_state_implemented_here": False,
            "cap_167_ordinary_life_functioning_implemented_here": False,
            "cap_168_growth_skill_model_implemented_here": False,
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
        item["signals"] = json.loads(item.pop("signals_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Thor Engine/Regulation Model"
        item["source_evidence_mutated"] = False
        item["ellie_state_mutated"] = False
        item["relationship_wall_mutated"] = False
        item["gates_mutated"] = False
        item["consent_mutated"] = False
        item["calibration_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        state_horizon: str,
        signals: list[dict[str, Any]],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        state_horizon = self._clean(state_horizon, 120)
        if not relation_id or not state_horizon:
            raise ValueError(
                ERROR + ": relation_id and state_horizon are required"
            )
        self.store.get_relation(relation_id)

        normalized = self._normalize_signals(signals)
        decision = self._decision(normalized)
        metadata = self._metadata()
        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "signal_classes": [
                {
                    "signal_id": item["signal_id"],
                    "classification": decision["classes"][
                        item["signal_id"]
                    ],
                }
                for item in normalized
            ],
            "affect_descriptions": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["affect_description"],
                }
                for item in normalized
                if item["affect_description"] is not None
            ],
            "control_descriptions": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["control_description"],
                }
                for item in normalized
                if item["control_description"] is not None
            ],
            "behavior_descriptions": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["behavior_description"],
                }
                for item in normalized
                if item["behavior_description"] is not None
            ],
            "explicit_live_conflict": decision[
                "explicit_live_conflict"
            ],
            "ellie_state_inferred": False,
            "relationship_wall_motion_performed": False,
            "gate_motion_performed": False,
            "consent_change_performed": False,
            "calibration_change_performed": False,
            "recovery_state_adjudicated": False,
        }
        source_manifest = {
            "state_horizon": state_horizon,
            "signals": normalized,
            "source_contract": {
                "suppression_regulation_owned_by_thor_engine": True,
                "self_report_and_behavior_inputs_supported": True,
                "forcing_feelings_near_zero_is_overcorrection": True,
                "forced_near_zero_is_not_regulation_success": True,
                "low_affect_alone_is_not_classifying": True,
                "stable_day_alone_is_not_regulation_proof": True,
                "regulation_pattern_requires_feelings_present": True,
                "regulation_pattern_requires_no_forced_near_zero": True,
                "regulation_pattern_requires_regulated_behavior": True,
                "missing_source_remains_unknown": True,
                "contradictions_preserved": True,
                "thor_state_is_not_ellie_state": True,
                "classification_cannot_move_ellie_wall": True,
                "classification_cannot_redefine_gates_or_consent": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM thor_suppression_regulation_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(
                item["evaluation_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "thor-suppression-regulation-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO thor_suppression_regulation_evaluations(
                    evaluation_id,relation_id,state_horizon,
                    result_state,status,live_signal_count,
                    historical_signal_count,unresolved_signal_count,
                    contradictory_signal_count,suppression_signal_count,
                    regulation_signal_count,signals_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    len(decision["live_signals"]),
                    len(decision["historical_signals"]),
                    len(decision["unresolved_signals"]),
                    len(decision["contradictory_signals"]),
                    len(decision["suppression_signals"]),
                    len(decision["regulation_signals"]),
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
                SELECT * FROM thor_suppression_regulation_evaluations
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
                SELECT * FROM thor_suppression_regulation_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        decision = self._decision(item["signals"])
        expected_source_hash = self._source_hash(
            item["source_manifest"],
            item["result"],
        )
        expected_fingerprint = self._fingerprint(
            expected_source_hash,
            item["metadata"],
        )
        errors: list[str] = []

        if item["source_manifest"].get("signals") != item["signals"]:
            errors.append("signals_payload_mismatch")
        if (
            item["source_manifest"].get("state_horizon")
            != item["state_horizon"]
        ):
            errors.append("state_horizon_mismatch")
        if item["result"].get("result_state") != item["result_state"]:
            errors.append("result_payload_state_mismatch")
        if item["result"].get("status") != item["status"]:
            errors.append("result_payload_status_mismatch")
        if item["result_state"] != decision["result_state"]:
            errors.append("result_state_mismatch")
        if item["status"] != decision["status"]:
            errors.append("status_mismatch")

        expected_classes = [
            {
                "signal_id": signal["signal_id"],
                "classification": decision["classes"][
                    signal["signal_id"]
                ],
            }
            for signal in item["signals"]
        ]
        if item["result"].get("signal_classes") != expected_classes:
            errors.append("signal_classes_mismatch")

        count_checks = {
            "live_signal_count": len(decision["live_signals"]),
            "historical_signal_count": len(
                decision["historical_signals"]
            ),
            "unresolved_signal_count": len(
                decision["unresolved_signals"]
            ),
            "contradictory_signal_count": len(
                decision["contradictory_signals"]
            ),
            "suppression_signal_count": len(
                decision["suppression_signals"]
            ),
            "regulation_signal_count": len(
                decision["regulation_signals"]
            ),
        }
        for key, expected in count_checks.items():
            if item[key] != expected:
                errors.append(key + "_mismatch")

        if item["source_manifest_sha256"] != expected_source_hash:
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
                SELECT * FROM thor_suppression_regulation_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()

        return [self._item(row) for row in rows]
