"""CAP-136 high-state settlement policy.

At high/saturated relationship state, ordinary same-direction recurrence can
reinforce settlement/confidence without forcing center movement or escalation.
This classifier is read-only with respect to relationship, floor, selection,
enactment, consent, gate, and calibration state.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

SCHEMA = "MSC-HIGH-STATE-SETTLEMENT-POLICY-1.0"
ERROR = "MSC-RC-HIGH-STATE-SETTLEMENT-001"
PRIMARY_AUTHORITY_LAW = "AUTH-023"
AUTHORITY_LAWS = (
    "AUTH-020", "AUTH-023", "AUTH-024", "AUTH-025", "AUTH-026",
    "AUTH-027", "AUTH-028", "AUTH-030", "AUTH-032", "AUTH-034",
    "AUTH-035", "AUTH-036", "AUTH-038", "AUTH-039", "AUTH-040",
)


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class HighStateSettlementPolicyEngine:
    """Classify explicit high-state + recurrence evidence."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS high_state_settlement_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    wall_key TEXT NOT NULL,
                    recurrence_key TEXT NOT NULL,
                    high_state_wall_json TEXT NOT NULL,
                    recurrence_state_json TEXT NOT NULL,
                    settlement_reinforcement_eligible INTEGER NOT NULL,
                    confidence_reinforcement_eligible INTEGER NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_high_state_settlement
                    ON high_state_settlement_evaluations(
                        relation_id,horizon_kind,wall_key,recurrence_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-136",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "Master Wall rules",
            "source_packet": "ordinary same-direction evidence",
            "source_semantic": "high-state wall + recurrence",
            "work_type": "ENGINE",
            "owner": "RelationshipState/HighStatePolicy",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "recovered_rule": (
                "ordinary same-direction evidence at high centers strengthens "
                "settlement/confidence rather than forcing escalation"
            ),
            "high_state_success_requires_center_movement": False,
            "high_state_success_requires_escalation": False,
            "same_direction_recurrence_can_support_settlement": True,
            "same_direction_recurrence_can_support_confidence": True,
            "policy_applies_numeric_settlement_delta": False,
            "policy_applies_numeric_confidence_delta": False,
            "policy_forces_center_movement": False,
            "policy_forces_center_hold": False,
            "policy_promotes_structural_floor": False,
            "policy_promotes_local_or_global_escalation": False,
            "policy_promotes_behavioral_selection": False,
            "policy_promotes_formal_selection": False,
            "policy_promotes_enactment": False,
            "policy_reopens_gate_or_consent": False,
            "policy_mutates_calibration": False,
            "missing_high_state_interpreted_as_false": False,
            "missing_recurrence_interpreted_as_false": False,
            "historical_state_promoted_to_current": False,
            "transaction_167_center_hold_implemented_here": False,
            "transaction_168_confidence_strengthening_implemented_here": False,
        }

    @classmethod
    def _explicit_bool(cls, value: Any, field: str) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, int) and not isinstance(value, bool):
            if value in (0, 1):
                return bool(value)
        if isinstance(value, str):
            token = value.strip().upper()
            if token in {"YES", "TRUE", "1", "ESTABLISHED", "HIGH", "SATURATED"}:
                return True
            if token in {"NO", "FALSE", "0", "NOT_ESTABLISHED", "NOT_HIGH", "UNSATURATED"}:
                return False
        raise ValueError(ERROR + ": " + field + " must be explicit YES/NO or 1/0")

    @classmethod
    def _normalize_wall(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": high_state_wall must be an object")
        wall_key = cls._clean(raw.get("wall_key"), 160)
        direction_key = cls._clean(raw.get("direction_key"), 300)
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        source_identity = cls._clean(raw.get("source_identity"), 300)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        if not wall_key or not direction_key:
            raise ValueError(ERROR + ": wall_key and direction_key are required")
        if "high_state" not in raw:
            raise ValueError(ERROR + ": high_state is required")
        if not all((source_ref, source_tier, source_identity)):
            raise ValueError(ERROR + ": source_ref, source_tier, and source_identity are required")
        raw_high = raw.get("high_state")
        item = {
            "wall_key": wall_key,
            "direction_key": direction_key,
            "high_state": raw_high,
            "normalized_high_state": cls._explicit_bool(raw_high, "high_state"),
            "center_value": raw.get("center_value"),
            "state_label": cls._clean(raw.get("state_label"), 200) or None,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "observed_at": observed_at or None,
            "metadata": dict(raw.get("metadata")) if isinstance(raw.get("metadata"), dict) else {},
        }
        _json(item)
        return item

    @classmethod
    def _normalize_recurrence(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": recurrence_state must be an object")
        recurrence_key = cls._clean(raw.get("recurrence_key"), 300)
        direction_key = cls._clean(raw.get("direction_key"), 300)
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        source_identity = cls._clean(raw.get("source_identity"), 300)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        if not recurrence_key or not direction_key:
            raise ValueError(ERROR + ": recurrence_key and direction_key are required")
        if "recurrence_established" not in raw or "ordinary_evidence" not in raw:
            raise ValueError(ERROR + ": recurrence_established and ordinary_evidence are required")
        if not all((source_ref, source_tier, source_identity)):
            raise ValueError(ERROR + ": source_ref, source_tier, and source_identity are required")
        count = raw.get("independent_episode_count")
        if count is not None and (
            isinstance(count, bool) or not isinstance(count, int) or count < 0
        ):
            raise ValueError(ERROR + ": independent_episode_count must be a nonnegative integer")
        raw_rec = raw.get("recurrence_established")
        raw_ord = raw.get("ordinary_evidence")
        item = {
            "recurrence_key": recurrence_key,
            "direction_key": direction_key,
            "recurrence_established": raw_rec,
            "normalized_recurrence_established": cls._explicit_bool(raw_rec, "recurrence_established"),
            "ordinary_evidence": raw_ord,
            "normalized_ordinary_evidence": cls._explicit_bool(raw_ord, "ordinary_evidence"),
            "independent_episode_count": count,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "observed_at": observed_at or None,
            "metadata": dict(raw.get("metadata")) if isinstance(raw.get("metadata"), dict) else {},
        }
        _json(item)
        return item

    @staticmethod
    def _result(high_state: bool, recurrence: bool, ordinary: bool, same_direction: bool) -> tuple[str, str, bool, bool]:
        if not high_state:
            return "NOT_HIGH_STATE_POLICY_APPLICABLE", "STATE_RESOLVED", False, False
        if not recurrence:
            return "HIGH_STATE_NO_RECURRENCE_REINFORCEMENT", "STATE_RESOLVED", False, False
        if not ordinary:
            return "HIGH_STATE_NON_ORDINARY_EVIDENCE_REQUIRES_SEPARATE_ADJUDICATION", "STATE_RESOLVED", False, False
        if not same_direction:
            return "HIGH_STATE_DIRECTION_MISMATCH_NO_REINFORCEMENT", "STATE_RESOLVED", False, False
        return "HIGH_STATE_SETTLEMENT_CONFIDENCE_REINFORCEMENT", "STATE_RESOLVED", True, True

    @staticmethod
    def _source_hash(payload: dict[str, Any]) -> str:
        return hashlib.sha256(_json(payload).encode("utf-8")).hexdigest()

    @staticmethod
    def _fingerprint(source_hash: str, metadata: dict[str, Any]) -> str:
        return hashlib.sha256(_json({"source_manifest_sha256": source_hash, "metadata": metadata}).encode("utf-8")).hexdigest()

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["high_state_wall"] = json.loads(item.pop("high_state_wall_json"))
        item["recurrence_state"] = json.loads(item.pop("recurrence_state_json"))
        item["settlement_reinforcement_eligible"] = bool(item["settlement_reinforcement_eligible"])
        item["confidence_reinforcement_eligible"] = bool(item["confidence_reinforcement_eligible"])
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/HighStatePolicy"
        item["wall_mutated"] = False
        item["center_mutated"] = False
        item["floor_mutated"] = False
        item["settlement_density_mutated"] = False
        item["floor_confidence_mutated"] = False
        item["selection_mutated"] = False
        item["enactment_mutated"] = False
        item["consent_mutated"] = False
        item["calibration_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        horizon_kind: str,
        high_state_wall: dict[str, Any],
        recurrence_state: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        horizon_kind = self._clean(horizon_kind, 40).lower()
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(ERROR + ": horizon_kind must be current or historical")
        self.store.get_relation(relation_id)

        wall = self._normalize_wall(high_state_wall)
        recurrence = self._normalize_recurrence(recurrence_state)
        same_direction = wall["direction_key"] == recurrence["direction_key"]
        result_state, status, settlement_ok, confidence_ok = self._result(
            bool(wall["normalized_high_state"]),
            bool(recurrence["normalized_recurrence_established"]),
            bool(recurrence["normalized_ordinary_evidence"]),
            same_direction,
        )
        source_manifest = {
            "relation_id": relation_id,
            "horizon_kind": horizon_kind,
            "high_state_wall": wall,
            "recurrence_state": recurrence,
            "projection": {
                "semantic": "High-state settlement policy",
                "recovered_rule": (
                    "ordinary same-direction evidence at high centers strengthens "
                    "settlement/confidence rather than forcing escalation"
                ),
                "direction_match": same_direction,
                "settlement_reinforcement_eligible": settlement_ok,
                "confidence_reinforcement_eligible": confidence_ok,
                "center_movement_required_by_policy": False,
                "center_hold_adjudicated_here": False,
                "numeric_settlement_delta_applied": False,
                "numeric_confidence_delta_applied": False,
                "floor_promotion_applied": False,
                "local_or_global_escalation_promoted": False,
                "behavioral_selection_promoted": False,
                "formal_selection_promoted": False,
                "enactment_promoted": False,
                "gate_or_consent_reopened": False,
                "calibration_mutated": False,
                "episode_count_to_recurrence_formula_applied": False,
                "historical_state_promoted_to_current": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(source_manifest)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                "SELECT * FROM high_state_settlement_evaluations WHERE evaluation_fingerprint=?",
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(ERROR + ": existing state readback verification failed")
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-high-state-settlement-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO high_state_settlement_evaluations(
                    evaluation_id,relation_id,horizon_kind,wall_key,recurrence_key,
                    high_state_wall_json,recurrence_state_json,
                    settlement_reinforcement_eligible,confidence_reinforcement_eligible,
                    result_state,status,source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id, relation_id, horizon_kind, wall["wall_key"],
                    recurrence["recurrence_key"], _json(wall), _json(recurrence),
                    int(settlement_ok), int(confidence_ok), result_state, status,
                    _json(source_manifest), source_hash, fingerprint,
                    self._clean(note, 8000), _json(metadata), _now(),
                ),
            )
            row = con.execute(
                "SELECT * FROM high_state_settlement_evaluations WHERE evaluation_id=?",
                (evaluation_id,),
            ).fetchone()
        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        item["deduplicated"] = False
        return item

    def list_evaluations(self, relation_id: str, *, limit: int = 200) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM high_state_settlement_evaluations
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
                "SELECT * FROM high_state_settlement_evaluations WHERE evaluation_id=?",
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        source = item["source_manifest"]
        try:
            wall = self._normalize_wall(source.get("high_state_wall"))
            recurrence = self._normalize_recurrence(source.get("recurrence_state"))
        except (AttributeError, ValueError):
            wall = None
            recurrence = None
            errors.append("source_state_normalization_failed")

        if wall is not None and recurrence is not None:
            same_direction = wall["direction_key"] == recurrence["direction_key"]
            expected_result, expected_status, expected_settlement, expected_confidence = self._result(
                bool(wall["normalized_high_state"]),
                bool(recurrence["normalized_recurrence_established"]),
                bool(recurrence["normalized_ordinary_evidence"]),
                same_direction,
            )
            if item["high_state_wall"] != wall:
                errors.append("high_state_wall_mismatch")
            if item["recurrence_state"] != recurrence:
                errors.append("recurrence_state_mismatch")
            if item["wall_key"] != wall["wall_key"]:
                errors.append("wall_key_mismatch")
            if item["recurrence_key"] != recurrence["recurrence_key"]:
                errors.append("recurrence_key_mismatch")
            if item["settlement_reinforcement_eligible"] != expected_settlement:
                errors.append("settlement_reinforcement_mismatch")
            if item["confidence_reinforcement_eligible"] != expected_confidence:
                errors.append("confidence_reinforcement_mismatch")
            if item["result_state"] != expected_result:
                errors.append("result_state_mismatch")
            if item["status"] != expected_status:
                errors.append("status_mismatch")

        expected_hash = self._source_hash(item["source_manifest"])
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(expected_hash, item["metadata"])
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("evaluation_fingerprint_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("metadata_contract_mismatch")
        return {
            "ok": not errors,
            "errors": errors,
            "schema": SCHEMA,
            "evaluation_id": evaluation_id,
        }
