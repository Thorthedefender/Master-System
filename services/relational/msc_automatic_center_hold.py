"""CAP-138 automatic center-hold adjudication.

Learning Thor uses a conservative hold rule for calibration/live-wall centers:
same-band packets classified below the movement threshold do not mechanically
recenter the current state. They can be routed onward for separate confidence
or sediment handling. Persistent edge displacement or an explicit
at/above-threshold packet may create a recenter candidate, but this engine
never performs the recenter itself.

The source does not provide one universal numeric movement threshold, so this
adapter preserves the governed source classification instead of inventing one.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-AUTOMATIC-CENTER-HOLD-1.0"
ERROR = "MSC-RC-AUTOMATIC-CENTER-HOLD-001"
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
VALID_THRESHOLD_STATES = {
    "BELOW_MOVEMENT_THRESHOLD",
    "AT_OR_ABOVE_MOVEMENT_THRESHOLD",
    "UNKNOWN",
}
VALID_DIRECTIONS = {"SAME_DIRECTION", "OPPOSING", "MIXED", "UNKNOWN"}


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AutomaticCenterHoldEngine:
    """Adjudicate HOLD versus recenter-candidate without mutating centers."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS automatic_center_hold_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    lane_key TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    hold_center INTEGER NOT NULL,
                    recenter_candidate INTEGER NOT NULL,
                    confidence_route_eligible INTEGER NOT NULL,
                    eligibility_basis TEXT NOT NULL,
                    current_state_json TEXT NOT NULL,
                    packet_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_center_hold
                    ON automatic_center_hold_evaluations(
                        relation_id,lane_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _normalize_center(value: Any) -> int | float | list[float] | str:
        if isinstance(value, bool) or value is None:
            raise ValueError(ERROR + ": current center is required")
        if isinstance(value, (int, float)):
            number = float(value)
            if not math.isfinite(number):
                raise ValueError(ERROR + ": current center must be finite")
            return int(number) if isinstance(value, int) else number
        if isinstance(value, list):
            if not value:
                raise ValueError(ERROR + ": current center vector cannot be empty")
            result: list[float] = []
            for item in value:
                if isinstance(item, bool):
                    raise ValueError(ERROR + ": current center vector contains boolean")
                try:
                    number = float(item)
                except (TypeError, ValueError):
                    raise ValueError(ERROR + ": current center vector must be numeric")
                if not math.isfinite(number):
                    raise ValueError(ERROR + ": current center vector must be finite")
                result.append(number)
            return result
        text = str(value).strip()
        if not text:
            raise ValueError(ERROR + ": current center is required")
        return text[:1000]

    @classmethod
    def _normalize_current_state(cls, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": current_state must be an object")
        state_ref = cls._clean(value.get("state_ref"), 2000)
        source_horizon = cls._clean(value.get("source_horizon"), 120)
        source_tier = cls._clean(value.get("source_tier"), 30).lower()
        runtime_eligible = value.get("runtime_eligible")
        if not state_ref or not source_horizon:
            raise ValueError(ERROR + ": current state provenance is required")
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": current state source_tier is unsupported")
        if not isinstance(runtime_eligible, bool):
            raise ValueError(ERROR + ": current state runtime_eligible must be boolean")
        uncertainty = value.get("uncertainty")
        if isinstance(uncertainty, (dict, list)):
            uncertainty = json.loads(_json(uncertainty))
        elif uncertainty is not None:
            uncertainty = cls._clean(uncertainty, 1000)
        return {
            "center": cls._normalize_center(value.get("center")),
            "uncertainty": uncertainty,
            "state_ref": state_ref,
            "source_horizon": source_horizon,
            "source_tier": source_tier,
            "runtime_eligible": runtime_eligible,
        }

    @classmethod
    def _normalize_packet(cls, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": packet must be an object")
        source_ref = cls._clean(value.get("source_ref"), 2000)
        source_horizon = cls._clean(value.get("source_horizon"), 120)
        source_tier = cls._clean(value.get("source_tier"), 30).lower()
        threshold_state = cls._clean(
            value.get("movement_threshold_state"), 80
        ).upper()
        direction = cls._clean(value.get("direction"), 80).upper()
        same_band = value.get("same_band_micro_event")
        persistent_edge = value.get("persistent_edge_displacement")
        boundary_block = value.get("boundary_gate_blocks_motion", False)
        runtime_eligible = value.get("runtime_eligible")
        if not source_ref or not source_horizon:
            raise ValueError(ERROR + ": packet provenance is required")
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": packet source_tier is unsupported")
        if threshold_state not in VALID_THRESHOLD_STATES:
            raise ValueError(ERROR + ": packet movement threshold state is unsupported")
        if direction not in VALID_DIRECTIONS:
            raise ValueError(ERROR + ": packet direction is unsupported")
        for name, flag in (
            ("same_band_micro_event", same_band),
            ("persistent_edge_displacement", persistent_edge),
            ("boundary_gate_blocks_motion", boundary_block),
            ("runtime_eligible", runtime_eligible),
        ):
            if not isinstance(flag, bool):
                raise ValueError(ERROR + f": packet {name} must be boolean")
        return {
            "movement_threshold_state": threshold_state,
            "same_band_micro_event": same_band,
            "persistent_edge_displacement": persistent_edge,
            "direction": direction,
            "boundary_gate_blocks_motion": boundary_block,
            "source_ref": source_ref,
            "source_horizon": source_horizon,
            "source_tier": source_tier,
            "runtime_eligible": runtime_eligible,
        }

    @staticmethod
    def _decision(
        current_state: dict[str, Any],
        packet: dict[str, Any],
    ) -> dict[str, Any]:
        if not current_state["runtime_eligible"] or not packet["runtime_eligible"]:
            return {
                "result_state": "HISTORICAL_CENTER_HOLD_RECEIPT_ONLY",
                "status": "HISTORICAL_ONLY",
                "hold_center": True,
                "recenter_candidate": False,
                "confidence_route_eligible": False,
                "eligibility_basis": "NONLIVE_SOURCE",
            }
        if packet["boundary_gate_blocks_motion"]:
            return {
                "result_state": "CENTER_HOLD_BOUNDARY_GATE_OVERRIDE",
                "status": "HOLD",
                "hold_center": True,
                "recenter_candidate": False,
                "confidence_route_eligible": False,
                "eligibility_basis": "BOUNDARY_GATE_OVERRIDE",
            }
        if packet["movement_threshold_state"] == "UNKNOWN":
            return {
                "result_state": "UNKNOWN_MOVEMENT_THRESHOLD",
                "status": "UNKNOWN_NO_DATA",
                "hold_center": True,
                "recenter_candidate": False,
                "confidence_route_eligible": False,
                "eligibility_basis": "MOVEMENT_THRESHOLD_UNKNOWN",
            }
        if packet["persistent_edge_displacement"]:
            return {
                "result_state": "RECENTER_CANDIDATE_PERSISTENT_EDGE_DISPLACEMENT_PENDING_REVIEW",
                "status": "RECENTER_CANDIDATE",
                "hold_center": True,
                "recenter_candidate": True,
                "confidence_route_eligible": False,
                "eligibility_basis": "PERSISTENT_EDGE_DISPLACEMENT",
            }
        if packet["movement_threshold_state"] == "AT_OR_ABOVE_MOVEMENT_THRESHOLD":
            return {
                "result_state": "RECENTER_CANDIDATE_AT_OR_ABOVE_THRESHOLD_PENDING_REVIEW",
                "status": "RECENTER_CANDIDATE",
                "hold_center": True,
                "recenter_candidate": True,
                "confidence_route_eligible": False,
                "eligibility_basis": "AT_OR_ABOVE_MOVEMENT_THRESHOLD",
            }
        confidence_route = (
            packet["same_band_micro_event"]
            and packet["direction"] == "SAME_DIRECTION"
        )
        return {
            "result_state": "CENTER_HOLD_BELOW_MOVEMENT_THRESHOLD",
            "status": "HOLD",
            "hold_center": True,
            "recenter_candidate": False,
            "confidence_route_eligible": confidence_route,
            "eligibility_basis": (
                "SAME_BAND_BELOW_THRESHOLD"
                if packet["same_band_micro_event"]
                else "BELOW_MOVEMENT_THRESHOLD"
            ),
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-138",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_contract_class": "REPEATED_BEHAVIOR",
            "source_evidence": "C04 live walls",
            "work_type": "CALIBRATION",
            "owner": "Calibration/Hold Policy",
            "foundation_transactions": [10],
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "output_source_tier": "tier3",
            "numeric_universal_movement_threshold_invented": False,
            "below_threshold_packet_holds_center": True,
            "same_band_microevent_mechanically_recenters": False,
            "persistent_edge_displacement_can_create_candidate": True,
            "at_or_above_threshold_can_create_candidate": True,
            "recenter_candidate_moves_center": False,
            "confidence_route_applies_confidence_delta": False,
            "confidence_route_is_cap_139_handoff_only": True,
            "boundary_gate_override_wins": True,
            "derived_output_can_upgrade_source_tier": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_center": False,
            "evaluation_mutates_floor": False,
            "evaluation_mutates_confidence": False,
            "evaluation_mutates_thresholds": False,
            "evaluation_promotes_calibration_profile": False,
            "historical_packet_self_promotes_live": False,
            "cap_137_freeze_policy_implemented_here": False,
            "cap_139_confidence_strengthening_implemented_here": False,
            "cap_196_residual_tracking_implemented_here": False,
            "cap_197_candidate_staging_implemented_here": False,
            "cap_198_replay_validation_implemented_here": False,
            "cap_199_promotion_implemented_here": False,
        }

    @staticmethod
    def _source_hash(source_manifest: dict[str, Any], result: dict[str, Any]) -> str:
        return hashlib.sha256(
            _json({"source_manifest": source_manifest, "result": result}).encode("utf-8")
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
        for key in ("hold_center", "recenter_candidate", "confidence_route_eligible"):
            item[key] = bool(item[key])
        item["current_state"] = json.loads(item.pop("current_state_json"))
        item["packet"] = json.loads(item.pop("packet_json"))
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Calibration/Hold Policy"
        item["center_mutated"] = False
        item["wall_mutated"] = False
        item["confidence_mutated"] = False
        item["profile_promoted"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        lane_key: str,
        current_state: dict[str, Any],
        packet: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        lane_key = self._clean(lane_key, 160)
        if not relation_id or not lane_key:
            raise ValueError(ERROR + ": relation_id and lane_key are required")
        self.store.get_relation(relation_id)

        state = self._normalize_current_state(current_state)
        normalized_packet = self._normalize_packet(packet)
        decision = self._decision(state, normalized_packet)
        metadata = self._metadata()
        source_manifest = {
            "lane_key": lane_key,
            "current_state": state,
            "packet": normalized_packet,
            "source_contract": {
                "packet_below_movement_threshold": "CENTER_HOLD",
                "same_band_microevents_do_not_mechanically_recenter": True,
                "strengthen_confidence_floor_first_unless_persistent_edge_displacement": True,
                "success_can_occur_with_center_unchanged": True,
                "explicit_boundaries_gates_override_numeric_signals": True,
            },
        }
        result = {
            **decision,
            "center_before": state["center"],
            "center_after": state["center"],
            "center_delta_applied": 0,
            "confidence_delta_applied": 0,
            "floor_delta_applied": 0,
            "promotion_performed": False,
            "candidate_requires_later_review": bool(decision["recenter_candidate"]),
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM automatic_center_hold_evaluations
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

        evaluation_id = "rel-center-hold-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO automatic_center_hold_evaluations(
                    evaluation_id,relation_id,lane_key,result_state,status,
                    hold_center,recenter_candidate,confidence_route_eligible,
                    eligibility_basis,current_state_json,packet_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    lane_key,
                    decision["result_state"],
                    decision["status"],
                    int(decision["hold_center"]),
                    int(decision["recenter_candidate"]),
                    int(decision["confidence_route_eligible"]),
                    decision["eligibility_basis"],
                    _json(state),
                    _json(normalized_packet),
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
                SELECT * FROM automatic_center_hold_evaluations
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
        lane_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        lane_key = self._clean(lane_key, 160) or None
        limit = max(1, min(int(limit), 1000))
        sql = """
            SELECT * FROM automatic_center_hold_evaluations
            WHERE relation_id=?
        """
        params: list[Any] = [relation_id]
        if lane_key:
            sql += " AND lane_key=?"
            params.append(lane_key)
        sql += " ORDER BY created_at DESC,evaluation_id DESC LIMIT ?"
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(sql, tuple(params)).fetchall()
        return [self._item(row) for row in rows]

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM automatic_center_hold_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        errors: list[str] = []
        source = item["source_manifest"]
        state = source.get("current_state")
        packet = source.get("packet")
        if not isinstance(state, dict):
            errors.append("current_state_not_object")
            state = {}
        if not isinstance(packet, dict):
            errors.append("packet_not_object")
            packet = {}
        if source.get("lane_key") != item["lane_key"]:
            errors.append("lane_key_mismatch")
        if item["current_state"] != state:
            errors.append("current_state_mismatch")
        if item["packet"] != packet:
            errors.append("packet_mismatch")

        try:
            expected = self._decision(state, packet)
        except Exception:
            expected = None
            errors.append("decision_reconstruction_failed")
        if expected is not None:
            for key in (
                "result_state",
                "status",
                "hold_center",
                "recenter_candidate",
                "confidence_route_eligible",
                "eligibility_basis",
            ):
                if item[key] != expected[key]:
                    errors.append(key + "_mismatch")

        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        result = None
        if expected is not None:
            result = {
                **expected,
                "center_before": state.get("center"),
                "center_after": state.get("center"),
                "center_delta_applied": 0,
                "confidence_delta_applied": 0,
                "floor_delta_applied": 0,
                "promotion_performed": False,
                "candidate_requires_later_review": bool(
                    expected["recenter_candidate"]
                ),
            }
            expected_hash = self._source_hash(source, result)
            if expected_hash != item["source_manifest_sha256"]:
                errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            item["source_manifest_sha256"], item["metadata"]
        )
        if expected_fingerprint != item["evaluation_fingerprint"]:
            errors.append("evaluation_fingerprint_mismatch")

        return {
            "ok": not errors,
            "evaluation_id": evaluation_id,
            "schema": SCHEMA,
            "errors": errors,
            "source_manifest_sha256": item["source_manifest_sha256"],
            "evaluation_fingerprint": item["evaluation_fingerprint"],
            "center_mutated": False,
            "wall_mutated": False,
            "confidence_mutated": False,
            "profile_promoted": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "AutomaticCenterHoldEngine",
]
