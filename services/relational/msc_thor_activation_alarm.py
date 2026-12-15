"""CAP-163 Learning Thor activation/alarm state.

This engine owns Thor-side activation/alarm telemetry only. It records explicit
Thor self-report and event-grounded Thor-state signals, preserves qualitative
source wording, contradictions, and historical provenance, and emits an
explicit state without inventing a numeric anxiety/alarm threshold.

Thor-side activation is never Ellie-side evidence. It cannot move the
relationship wall, gates, consent, selection, enactment, calibration, or any
counterpart state.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-THOR-ACTIVATION-ALARM-STATE-1.0"
ERROR = "MSC-THOR-ACTIVATION-ALARM-001"

VALID_SIGNAL_KINDS = {"SELF_REPORT", "EVENT"}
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


class ThorActivationAlarmStateEngine:
    """Persist and classify Thor-side activation/alarm state."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS thor_activation_alarm_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    live_signal_count INTEGER NOT NULL,
                    historical_signal_count INTEGER NOT NULL,
                    unknown_signal_count INTEGER NOT NULL,
                    contradictory_signal_count INTEGER NOT NULL,
                    activation_present_signal_count INTEGER NOT NULL,
                    activation_absent_signal_count INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_thor_activation_alarm_relation
                    ON thor_activation_alarm_evaluations(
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
            raise ValueError(
                ERROR + f": signal {index} must be an object"
            )
        signal_id = cls._clean(raw.get("signal_id"), 300)
        signal_kind = cls._clean(
            raw.get("signal_kind"),
            40,
        ).upper()
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(
            raw.get("source_tier"),
            30,
        ).lower()
        source_horizon = cls._clean(
            raw.get("source_horizon"),
            120,
        )
        observed_at = cls._clean(raw.get("observed_at"), 120)
        activation_present = raw.get("activation_present")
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
        if activation_present is not None and not isinstance(
            activation_present,
            bool,
        ):
            raise ValueError(
                ERROR
                + f": signal {index} activation_present must be boolean or null"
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
            "activation_present": activation_present,
            "activation_magnitude": (
                cls._clean(raw.get("activation_magnitude"), 500)
                or None
            ),
            "alarm_scope": (
                cls._clean(raw.get("alarm_scope"), 500)
                or None
            ),
            "alarm_trigger": (
                cls._clean(raw.get("alarm_trigger"), 2000)
                or None
            ),
            "source_quote_or_summary": (
                cls._clean(
                    raw.get("source_quote_or_summary"),
                    4000,
                )
                or None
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
            if item["activation_present"] is None
        ]
        contradictory = [
            item for item in signals if item["contradictory"]
        ]

        live_present = [
            item
            for item in live
            if item["activation_present"] is True
        ]
        live_absent = [
            item
            for item in live
            if item["activation_present"] is False
        ]
        live_unknown = [
            item
            for item in live
            if item["activation_present"] is None
        ]

        explicit_live_conflict = bool(
            live_present and live_absent
        )
        if not signals:
            result_state = "UNKNOWN_NO_THOR_STATE_DATA"
            status = "UNKNOWN_NO_DATA"
        elif not live:
            result_state = "HISTORICAL_THOR_ACTIVATION_RECEIPT_ONLY"
            status = "HISTORICAL_ONLY"
        elif contradictory or explicit_live_conflict:
            result_state = "CONTRADICTORY_THOR_ACTIVATION_STATE"
            status = "CONTRADICTION_PRESERVED"
        elif live_present:
            result_state = "THOR_ACTIVATION_PRESENT"
            status = "OBSERVED"
        elif live_absent and not live_unknown:
            result_state = "THOR_ACTIVATION_EXPLICITLY_ABSENT"
            status = "OBSERVED"
        else:
            result_state = "UNKNOWN_THOR_ACTIVATION_STATE"
            status = "UNKNOWN_PARTIAL_DATA"

        return {
            "result_state": result_state,
            "status": status,
            "live_signals": live,
            "historical_signals": historical,
            "unknown_signals": unknown,
            "contradictory_signals": contradictory,
            "activation_present_signals": [
                item
                for item in signals
                if item["activation_present"] is True
            ],
            "activation_absent_signals": [
                item
                for item in signals
                if item["activation_present"] is False
            ],
            "explicit_live_conflict": explicit_live_conflict,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-163",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": ["C09", "RC7"],
            "work_type": "STATE MODEL",
            "owner": "Thor Engine/Alarm Model",
            "foundation_transactions": [12],
            "authority": "THOR_SIDE_ONLY",
            "source_authority": (
                "THOR-SIDE telemetry/derived state; "
                "insufficient for Ellie-side wall movement"
            ),
            "source_input_types": ["SELF_REPORT", "EVENT"],
            "qualitative_source_wording_preserved": True,
            "numeric_alarm_threshold_invented": False,
            "clinical_diagnosis_created": False,
            "missing_source_becomes_no_alarm": False,
            "contradictions_preserved": True,
            "thor_state_equals_ellie_state": False,
            "activation_implies_counterpart_desire": False,
            "activation_implies_relationship_movement": False,
            "activation_implies_selection": False,
            "activation_implies_enactment": False,
            "activation_implies_consent": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_ellie_state": False,
            "evaluation_mutates_relationship_wall": False,
            "evaluation_mutates_gates": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "cap_164_regulation_state_implemented_here": False,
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
        item["owner"] = "Thor Engine/Alarm Model"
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
            "activation_magnitudes": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["activation_magnitude"],
                }
                for item in normalized
                if item["activation_magnitude"] is not None
            ],
            "alarm_scopes": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["alarm_scope"],
                }
                for item in normalized
                if item["alarm_scope"] is not None
            ],
            "explicit_live_conflict": decision[
                "explicit_live_conflict"
            ],
            "ellie_state_inferred": False,
            "relationship_wall_motion_performed": False,
            "gate_motion_performed": False,
            "consent_change_performed": False,
            "calibration_change_performed": False,
            "regulation_state_adjudicated": False,
            "recovery_state_adjudicated": False,
        }
        source_manifest = {
            "state_horizon": state_horizon,
            "signals": normalized,
            "source_contract": {
                "thor_side_alarm_state_owned_by_thor_engine": True,
                "self_report_and_event_inputs_supported": True,
                "source_wording_preserved": True,
                "numeric_threshold_required": False,
                "missing_source_remains_unknown": True,
                "contradictions_preserved": True,
                "thor_state_is_not_ellie_state": True,
                "thor_activation_cannot_move_ellie_wall": True,
                "thor_activation_cannot_redefine_gates_or_consent": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM thor_activation_alarm_evaluations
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

        evaluation_id = "thor-alarm-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO thor_activation_alarm_evaluations(
                    evaluation_id,relation_id,state_horizon,
                    result_state,status,live_signal_count,
                    historical_signal_count,unknown_signal_count,
                    contradictory_signal_count,
                    activation_present_signal_count,
                    activation_absent_signal_count,signals_json,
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
                    len(decision["activation_present_signals"]),
                    len(decision["activation_absent_signals"]),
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
                SELECT * FROM thor_activation_alarm_evaluations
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
                SELECT * FROM thor_activation_alarm_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        return [self._item(row) for row in rows]

    def verify_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM thor_activation_alarm_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        errors: list[str] = []
        manifest = item["source_manifest"]
        signals = manifest.get("signals")
        contract = manifest.get("source_contract")

        if not isinstance(signals, list):
            errors.append("signals_manifest_not_list")
            signals = []
        if not isinstance(contract, dict):
            errors.append("source_contract_not_object")
            contract = {}

        if item["signals"] != signals:
            errors.append("signals_payload_mismatch")
        if manifest.get("state_horizon") != item["state_horizon"]:
            errors.append("state_horizon_mismatch")

        expected = self._decision(signals)
        expected_result = {
            "result_state": expected["result_state"],
            "status": expected["status"],
            "activation_magnitudes": [
                {
                    "signal_id": value["signal_id"],
                    "value": value["activation_magnitude"],
                }
                for value in signals
                if value.get("activation_magnitude") is not None
            ],
            "alarm_scopes": [
                {
                    "signal_id": value["signal_id"],
                    "value": value["alarm_scope"],
                }
                for value in signals
                if value.get("alarm_scope") is not None
            ],
            "explicit_live_conflict": expected[
                "explicit_live_conflict"
            ],
            "ellie_state_inferred": False,
            "relationship_wall_motion_performed": False,
            "gate_motion_performed": False,
            "consent_change_performed": False,
            "calibration_change_performed": False,
            "regulation_state_adjudicated": False,
            "recovery_state_adjudicated": False,
        }
        if item["result"] != expected_result:
            errors.append("result_payload_mismatch")
        if item["result_state"] != expected["result_state"]:
            errors.append("result_state_mismatch")
        if item["status"] != expected["status"]:
            errors.append("status_mismatch")

        counts = {
            "live_signal_count": len(expected["live_signals"]),
            "historical_signal_count": len(
                expected["historical_signals"]
            ),
            "unknown_signal_count": len(expected["unknown_signals"]),
            "contradictory_signal_count": len(
                expected["contradictory_signals"]
            ),
            "activation_present_signal_count": len(
                expected["activation_present_signals"]
            ),
            "activation_absent_signal_count": len(
                expected["activation_absent_signals"]
            ),
        }
        for key, expected_value in counts.items():
            if item[key] != expected_value:
                errors.append(key + "_mismatch")

        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        if contract.get(
            "thor_state_is_not_ellie_state"
        ) is not True:
            errors.append("thor_ellie_state_firewall_missing")
        if contract.get(
            "missing_source_remains_unknown"
        ) is not True:
            errors.append("missing_source_firewall_missing")

        expected_hash = self._source_hash(
            manifest,
            expected_result,
        )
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
