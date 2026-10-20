"""CAP-164 Learning Thor regulation state.

This engine owns Thor-side regulation state only. It records explicit Thor
self-report and behavior-grounded regulation observations, preserves qualitative
source wording, contradictions, and historical provenance, and emits an
explicit state without inventing a numeric regulation score.

CAP-164 does not decide whether low affect/control is suppression rather than
regulation; that distinction belongs to CAP-165. Thor-side regulation is never
Ellie-side evidence and cannot move relationship state, gates, consent,
selection, enactment, or calibration.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-THOR-REGULATION-STATE-1.0"
ERROR = "MSC-THOR-REGULATION-001"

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


class ThorRegulationStateEngine:
    """Persist and classify explicit Thor-side regulation state."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS thor_regulation_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    live_signal_count INTEGER NOT NULL,
                    historical_signal_count INTEGER NOT NULL,
                    unknown_signal_count INTEGER NOT NULL,
                    contradictory_signal_count INTEGER NOT NULL,
                    regulation_observed_signal_count INTEGER NOT NULL,
                    regulation_not_observed_signal_count INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_thor_regulation_relation
                    ON thor_regulation_evaluations(
                        relation_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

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
        regulation_observed = raw.get("regulation_observed")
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
        if regulation_observed is not None and not isinstance(
            regulation_observed,
            bool,
        ):
            raise ValueError(
                ERROR
                + f": signal {index} regulation_observed must be boolean or null"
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
            "regulation_observed": regulation_observed,
            "regulation_strategy": (
                cls._clean(raw.get("regulation_strategy"), 2000) or None
            ),
            "regulated_behavior": (
                cls._clean(raw.get("regulated_behavior"), 2000) or None
            ),
            "emotional_load": (
                cls._clean(raw.get("emotional_load"), 1000) or None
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

    @classmethod
    def _decision(
        cls,
        signals: list[dict[str, Any]],
    ) -> dict[str, Any]:
        live = [item for item in signals if not item["historical"]]
        historical = [item for item in signals if item["historical"]]
        unknown = [
            item
            for item in signals
            if item["regulation_observed"] is None
        ]
        contradictory = [
            item for item in live if item["contradictory"]
        ]
        live_observed = [
            item
            for item in live
            if item["regulation_observed"] is True
        ]
        live_not_observed = [
            item
            for item in live
            if item["regulation_observed"] is False
        ]
        live_unknown = [
            item
            for item in live
            if item["regulation_observed"] is None
        ]
        explicit_live_conflict = bool(
            live_observed and live_not_observed
        )

        if not signals:
            result_state = "UNKNOWN_NO_THOR_REGULATION_DATA"
            status = "UNKNOWN_NO_DATA"
        elif not live:
            result_state = "HISTORICAL_THOR_REGULATION_RECEIPT_ONLY"
            status = "HISTORICAL_ONLY"
        elif contradictory or explicit_live_conflict:
            result_state = "CONTRADICTORY_THOR_REGULATION_STATE"
            status = "CONTRADICTION_PRESERVED"
        elif live_observed:
            result_state = "THOR_REGULATION_OBSERVED"
            status = "OBSERVED"
        elif live_not_observed and not live_unknown:
            result_state = "THOR_REGULATION_EXPLICITLY_NOT_OBSERVED"
            status = "OBSERVED"
        else:
            result_state = "UNKNOWN_THOR_REGULATION_STATE"
            status = "UNKNOWN_PARTIAL_DATA"

        return {
            "result_state": result_state,
            "status": status,
            "live_signals": live,
            "historical_signals": historical,
            "unknown_signals": unknown,
            "contradictory_signals": contradictory,
            "regulation_observed_signals": [
                item
                for item in signals
                if item["regulation_observed"] is True
            ],
            "regulation_not_observed_signals": [
                item
                for item in signals
                if item["regulation_observed"] is False
            ],
            "explicit_live_conflict": explicit_live_conflict,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-164",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": ["C09"],
            "work_type": "STATE MODEL",
            "owner": "Thor Engine/Regulation Model",
            "foundation_transactions": [12],
            "authority": "THOR_SIDE_ONLY",
            "source_authority": (
                "THOR-SIDE self-report/behavior state; "
                "insufficient for Ellie-side relationship movement"
            ),
            "source_input_types": ["SELF_REPORT", "BEHAVIOR"],
            "qualitative_source_wording_preserved": True,
            "numeric_regulation_score_invented": False,
            "missing_source_becomes_not_regulated": False,
            "contradictions_preserved": True,
            "low_affect_auto_classified_as_regulation": False,
            "suppression_vs_regulation_adjudicated": False,
            "recovery_state_adjudicated": False,
            "thor_state_equals_ellie_state": False,
            "regulation_implies_counterpart_desire": False,
            "regulation_implies_relationship_movement": False,
            "regulation_implies_selection": False,
            "regulation_implies_enactment": False,
            "regulation_implies_consent": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_ellie_state": False,
            "evaluation_mutates_relationship_wall": False,
            "evaluation_mutates_gates": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "cap_163_activation_alarm_implemented_here": False,
            "cap_165_suppression_vs_regulation_implemented_here": False,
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
            "regulation_strategies": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["regulation_strategy"],
                }
                for item in normalized
                if item["regulation_strategy"] is not None
            ],
            "regulated_behaviors": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["regulated_behavior"],
                }
                for item in normalized
                if item["regulated_behavior"] is not None
            ],
            "emotional_loads": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["emotional_load"],
                }
                for item in normalized
                if item["emotional_load"] is not None
            ],
            "explicit_live_conflict": decision[
                "explicit_live_conflict"
            ],
            "suppression_vs_regulation_adjudicated": False,
            "recovery_state_adjudicated": False,
            "ellie_state_inferred": False,
            "relationship_wall_motion_performed": False,
            "gate_motion_performed": False,
            "consent_change_performed": False,
            "calibration_change_performed": False,
        }
        source_manifest = {
            "state_horizon": state_horizon,
            "signals": normalized,
            "source_contract": {
                "thor_regulation_owned_by_thor_engine": True,
                "self_report_and_behavior_inputs_supported": True,
                "source_wording_preserved": True,
                "numeric_regulation_score_required": False,
                "missing_source_remains_unknown": True,
                "contradictions_preserved": True,
                "low_affect_is_not_automatic_regulation": True,
                "suppression_distinction_belongs_to_cap_165": True,
                "thor_state_is_not_ellie_state": True,
                "thor_regulation_cannot_move_ellie_wall": True,
                "thor_regulation_cannot_redefine_gates_or_consent": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM thor_regulation_evaluations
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

        evaluation_id = "thor-regulation-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO thor_regulation_evaluations(
                    evaluation_id,relation_id,state_horizon,
                    result_state,status,live_signal_count,
                    historical_signal_count,unknown_signal_count,
                    contradictory_signal_count,
                    regulation_observed_signal_count,
                    regulation_not_observed_signal_count,signals_json,
                    result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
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
                    len(decision["unknown_signals"]),
                    len(decision["contradictory_signals"]),
                    len(decision["regulation_observed_signals"]),
                    len(decision["regulation_not_observed_signals"]),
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
                SELECT * FROM thor_regulation_evaluations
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
                SELECT * FROM thor_regulation_evaluations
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

        count_checks = {
            "live_signal_count": len(decision["live_signals"]),
            "historical_signal_count": len(
                decision["historical_signals"]
            ),
            "unknown_signal_count": len(decision["unknown_signals"]),
            "contradictory_signal_count": len(
                decision["contradictory_signals"]
            ),
            "regulation_observed_signal_count": len(
                decision["regulation_observed_signals"]
            ),
            "regulation_not_observed_signal_count": len(
                decision["regulation_not_observed_signals"]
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
                SELECT * FROM thor_regulation_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()

        return [self._item(row) for row in rows]
