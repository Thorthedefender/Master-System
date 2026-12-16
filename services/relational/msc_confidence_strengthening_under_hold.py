"""CAP-139 confidence-strengthening under center hold.

Learning Thor repeatedly routes same-direction evidence into qualitative
confidence strengthening while the center and structural floor remain held.
The source uses explicit qualitative effects (for example TINY, SMALL, or
SMALL-TO-MODERATE) rather than one universal numeric confidence formula.

This engine preserves independent episode history, source-assessed qualitative
strength, dimension targeting, contradictions, and historical/live lanes. It
never converts confidence support into center movement, floor movement,
selection, enactment, consent, or calibration promotion.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from collections import Counter
from datetime import date, datetime, timezone
from typing import Any


SCHEMA = "MSC-CONFIDENCE-STRENGTHENING-UNDER-HOLD-1.0"
ERROR = "MSC-RC-CONFIDENCE-STRENGTHENING-001"
PRIMARY_AUTHORITY_LAW = "AUTH-034"
AUTHORITY_LAWS = (
    "AUTH-023",
    "AUTH-024",
    "AUTH-027",
    "AUTH-032",
    "AUTH-034",
    "AUTH-038",
    "AUTH-039",
)
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}
VALID_DIRECTIONS = {"SAME_DIRECTION", "OPPOSING", "MIXED", "UNKNOWN"}
VALID_EFFECTS = {
    "NONE",
    "TINY",
    "TINY_TO_SMALL",
    "SMALL",
    "SMALL_TO_MODERATE",
    "MODERATE",
    "SOURCE_NATIVE_OTHER",
}
VALID_STATE = {"HOLD", "NOT_HELD", "UNKNOWN"}


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ConfidenceStrengtheningUnderHoldEngine:
    """Preserve qualitative confidence strengthening without moving the center."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS confidence_strengthening_hold_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    lane_key TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    eligible_episode_count INTEGER NOT NULL,
                    unique_day_count INTEGER NOT NULL,
                    direction_conflict_present INTEGER NOT NULL,
                    latest_explicit_effect TEXT,
                    current_state_json TEXT NOT NULL,
                    episode_history_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_confidence_strengthening_hold
                    ON confidence_strengthening_hold_evaluations(
                        relation_id,lane_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _normalize_current_state(cls, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": current_state must be an object")
        hold_state = cls._clean(value.get("hold_state"), 40).upper()
        source_ref = cls._clean(value.get("source_ref"), 2000)
        source_horizon = cls._clean(value.get("source_horizon"), 120)
        source_tier = cls._clean(value.get("source_tier"), 30).lower()
        runtime_eligible = value.get("runtime_eligible")
        if hold_state not in VALID_STATE:
            raise ValueError(ERROR + ": current hold_state is unsupported")
        if not source_ref or not source_horizon:
            raise ValueError(ERROR + ": current state provenance is required")
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": current state source_tier is unsupported")
        if not isinstance(runtime_eligible, bool):
            raise ValueError(ERROR + ": current state runtime_eligible must be boolean")
        center = value.get("center")
        confidence_state = value.get("confidence_state")
        return {
            "hold_state": hold_state,
            "center": json.loads(_json(center)),
            "confidence_state": json.loads(_json(confidence_state)),
            "source_ref": source_ref,
            "source_horizon": source_horizon,
            "source_tier": source_tier,
            "runtime_eligible": runtime_eligible,
        }

    @classmethod
    def _normalize_episode(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every episode must be an object")
        episode_id = cls._clean(raw.get("episode_id"), 300)
        independence_key = cls._clean(raw.get("independence_key"), 300)
        episode_day = cls._clean(raw.get("episode_day"), 20)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        direction = cls._clean(raw.get("direction"), 80).upper()
        effect = cls._clean(raw.get("confidence_effect"), 80).upper().replace("-", "_")
        source_native_effect = cls._clean(raw.get("source_native_effect"), 300)
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        center_held = raw.get("center_held")
        boundary = raw.get("boundary_or_correction_present", False)
        runtime_eligible = raw.get("runtime_eligible")
        if not all((episode_id, independence_key, episode_day, source_ref, source_horizon)):
            raise ValueError(ERROR + ": episode identity/provenance fields are required")
        try:
            parsed_day = date.fromisoformat(episode_day)
        except ValueError as exc:
            raise ValueError(ERROR + ": episode_day must be YYYY-MM-DD") from exc
        if direction not in VALID_DIRECTIONS:
            raise ValueError(ERROR + ": episode direction is unsupported")
        if effect not in VALID_EFFECTS:
            raise ValueError(ERROR + ": episode confidence_effect is unsupported")
        if effect == "SOURCE_NATIVE_OTHER" and not source_native_effect:
            raise ValueError(
                ERROR + ": SOURCE_NATIVE_OTHER requires source_native_effect"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": episode source_tier is unsupported")
        for name, flag in (
            ("center_held", center_held),
            ("boundary_or_correction_present", boundary),
            ("runtime_eligible", runtime_eligible),
        ):
            if not isinstance(flag, bool):
                raise ValueError(ERROR + f": episode {name} must be boolean")
        dimensions = raw.get("dimensions")
        if dimensions is None:
            dimensions = []
        if not isinstance(dimensions, list):
            raise ValueError(ERROR + ": episode dimensions must be a list")
        normalized_dimensions: list[str] = []
        for item in dimensions:
            value = cls._clean(item, 120)
            if value and value not in normalized_dimensions:
                normalized_dimensions.append(value)
        return {
            "episode_id": episode_id,
            "independence_key": independence_key,
            "episode_day": parsed_day.isoformat(),
            "observed_at": observed_at or None,
            "direction": direction,
            "confidence_effect": effect,
            "source_native_effect": source_native_effect or None,
            "dimensions": normalized_dimensions,
            "center_held": center_held,
            "boundary_or_correction_present": boundary,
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
            raise ValueError(ERROR + ": episode_history must be a list")
        by_id: dict[str, dict[str, Any]] = {}
        independence_owner: dict[str, str] = {}
        for raw in value:
            item = cls._normalize_episode(raw)
            prior = by_id.get(item["episode_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(ERROR + ": conflicting duplicate episode_id")
                continue
            owner = independence_owner.get(item["independence_key"])
            if owner is not None and owner != item["episode_id"]:
                raise ValueError(
                    ERROR + ": independence_key cannot be stacked across episodes"
                )
            independence_owner[item["independence_key"]] = item["episode_id"]
            by_id[item["episode_id"]] = item
        return sorted(
            by_id.values(),
            key=lambda item: (
                item["episode_day"],
                str(item.get("observed_at") or ""),
                item["episode_id"],
            ),
        )

    @staticmethod
    def _decision(
        current_state: dict[str, Any],
        episodes: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if not current_state["runtime_eligible"]:
            return {
                "result_state": "HISTORICAL_CONFIDENCE_RECEIPT_ONLY",
                "status": "HISTORICAL_ONLY",
                "eligible_episodes": [],
                "latest_explicit_effect": None,
                "confidence_strengthening_supported": False,
                "direction_conflict_present": False,
            }
        if current_state["hold_state"] == "UNKNOWN":
            return {
                "result_state": "UNKNOWN_CURRENT_HOLD_STATE",
                "status": "UNKNOWN_NO_DATA",
                "eligible_episodes": [],
                "latest_explicit_effect": None,
                "confidence_strengthening_supported": False,
                "direction_conflict_present": False,
            }
        if current_state["hold_state"] != "HOLD":
            return {
                "result_state": "NOT_APPLICABLE_CENTER_NOT_HELD",
                "status": "NOT_APPLICABLE",
                "eligible_episodes": [],
                "latest_explicit_effect": None,
                "confidence_strengthening_supported": False,
                "direction_conflict_present": False,
            }
        if not episodes:
            return {
                "result_state": "UNKNOWN_NO_EPISODE_HISTORY",
                "status": "UNKNOWN_NO_DATA",
                "eligible_episodes": [],
                "latest_explicit_effect": None,
                "confidence_strengthening_supported": False,
                "direction_conflict_present": False,
            }

        live = [item for item in episodes if item["runtime_eligible"]]
        direction_conflict = any(
            item["direction"] in {"OPPOSING", "MIXED"}
            for item in live
        )
        eligible = [
            item
            for item in live
            if item["center_held"]
            and item["direction"] == "SAME_DIRECTION"
            and not item["boundary_or_correction_present"]
        ]
        explicit = [
            item for item in eligible if item["confidence_effect"] != "NONE"
        ]
        latest_effect = (
            explicit[-1]["confidence_effect"] if explicit else None
        )
        if explicit:
            return {
                "result_state": "CONFIDENCE_STRENGTHENING_SUPPORTED_UNDER_HOLD",
                "status": "STRENGTHENING_SUPPORTED",
                "eligible_episodes": eligible,
                "latest_explicit_effect": latest_effect,
                "confidence_strengthening_supported": True,
                "direction_conflict_present": direction_conflict,
            }
        if eligible:
            return {
                "result_state": "SAME_DIRECTION_HOLD_WITHOUT_EXPLICIT_CONFIDENCE_DELTA",
                "status": "HOLD_NO_EXPLICIT_DELTA",
                "eligible_episodes": eligible,
                "latest_explicit_effect": None,
                "confidence_strengthening_supported": False,
                "direction_conflict_present": direction_conflict,
            }
        return {
            "result_state": "NO_ELIGIBLE_SAME_DIRECTION_HOLD_EVIDENCE",
            "status": "NO_STRENGTHENING_SUPPORT",
            "eligible_episodes": [],
            "latest_explicit_effect": None,
            "confidence_strengthening_supported": False,
            "direction_conflict_present": direction_conflict,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-139",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_contract_class": "REPEATED_BEHAVIOR",
            "source_evidence": "C04/EOD artifacts",
            "work_type": "CALIBRATION",
            "owner": "Calibration/Confidence Model",
            "foundation_transactions": [10],
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "output_source_tier": "tier3",
            "qualitative_confidence_effects_preserved": True,
            "universal_numeric_confidence_formula_invented": False,
            "episode_count_to_confidence_formula_invented": False,
            "same_direction_hold_can_strengthen_confidence": True,
            "confidence_can_strengthen_with_center_delta_zero": True,
            "confidence_can_strengthen_with_floor_delta_zero": True,
            "confidence_strengthening_moves_center": False,
            "confidence_strengthening_moves_floor": False,
            "visual_comfort_implies_sexual_willingness": False,
            "confidence_implies_selection": False,
            "confidence_implies_enactment": False,
            "confidence_implies_consent": False,
            "boundary_or_correction_episode_strengthens_confidence": False,
            "direction_conflict_collapsed": False,
            "derived_output_can_upgrade_source_tier": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_center": False,
            "evaluation_mutates_floor": False,
            "evaluation_mutates_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration_overlay": False,
            "evaluation_promotes_calibration_profile": False,
            "historical_episode_self_promotes_live": False,
            "cap_138_center_hold_implemented_here": False,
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
        item["direction_conflict_present"] = bool(
            item["direction_conflict_present"]
        )
        item["current_state"] = json.loads(item.pop("current_state_json"))
        item["episode_history"] = json.loads(item.pop("episode_history_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Calibration/Confidence Model"
        item["center_mutated"] = False
        item["floor_mutated"] = False
        item["wall_mutated"] = False
        item["profile_promoted"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        lane_key: str,
        current_state: dict[str, Any],
        episode_history: list[dict[str, Any]],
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
        episodes = self._normalize_history(episode_history)
        decision = self._decision(state, episodes)
        eligible = decision["eligible_episodes"]
        unique_days = sorted({item["episode_day"] for item in eligible})
        direction_counts = dict(
            sorted(Counter(item["direction"] for item in episodes).items())
        )
        targeted_dimensions = sorted(
            {
                dimension
                for item in eligible
                for dimension in item["dimensions"]
            }
        )
        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "confidence_strengthening_supported": decision[
                "confidence_strengthening_supported"
            ],
            "latest_explicit_effect": decision["latest_explicit_effect"],
            "eligible_episode_count": len(eligible),
            "unique_day_count": len(unique_days),
            "cross_day_recurrence": len(unique_days) >= 2,
            "direction_conflict_present": decision[
                "direction_conflict_present"
            ],
            "direction_counts": direction_counts,
            "targeted_dimensions": targeted_dimensions,
            "center_delta_applied": 0,
            "floor_delta_applied": 0,
            "selection_delta_applied": 0,
            "enactment_delta_applied": 0,
            "consent_delta_applied": 0,
            "promotion_performed": False,
        }
        metadata = self._metadata()
        source_manifest = {
            "lane_key": lane_key,
            "current_state": state,
            "episode_history": episodes,
            "source_contract": {
                "same_direction_evidence_under_hold_can_strengthen_confidence": True,
                "qualitative_source_effects_preserved": True,
                "center_can_hold_while_confidence_strengthens": True,
                "floor_can_hold_while_confidence_strengthens": True,
                "do_not_convert_confidence_into_center_points_without_cleaner_evidence": True,
                "visual_comfort_is_not_sexual_willingness_or_consent": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM confidence_strengthening_hold_evaluations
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

        evaluation_id = "rel-confidence-hold-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO confidence_strengthening_hold_evaluations(
                    evaluation_id,relation_id,lane_key,result_state,status,
                    eligible_episode_count,unique_day_count,
                    direction_conflict_present,latest_explicit_effect,
                    current_state_json,episode_history_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    lane_key,
                    result["result_state"],
                    result["status"],
                    result["eligible_episode_count"],
                    result["unique_day_count"],
                    int(result["direction_conflict_present"]),
                    result["latest_explicit_effect"],
                    _json(state),
                    _json(episodes),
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
                SELECT * FROM confidence_strengthening_hold_evaluations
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
            SELECT * FROM confidence_strengthening_hold_evaluations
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
                SELECT * FROM confidence_strengthening_hold_evaluations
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
        episodes = source.get("episode_history")
        if not isinstance(state, dict):
            errors.append("current_state_not_object")
            state = {}
        if not isinstance(episodes, list):
            errors.append("episode_history_not_list")
            episodes = []
        if source.get("lane_key") != item["lane_key"]:
            errors.append("lane_key_mismatch")
        if item["current_state"] != state:
            errors.append("current_state_mismatch")
        if item["episode_history"] != episodes:
            errors.append("episode_history_mismatch")

        try:
            decision = self._decision(state, episodes)
            eligible = decision["eligible_episodes"]
            unique_days = sorted({ep["episode_day"] for ep in eligible})
            expected_result = {
                "result_state": decision["result_state"],
                "status": decision["status"],
                "confidence_strengthening_supported": decision[
                    "confidence_strengthening_supported"
                ],
                "latest_explicit_effect": decision["latest_explicit_effect"],
                "eligible_episode_count": len(eligible),
                "unique_day_count": len(unique_days),
                "cross_day_recurrence": len(unique_days) >= 2,
                "direction_conflict_present": decision[
                    "direction_conflict_present"
                ],
                "direction_counts": dict(
                    sorted(Counter(ep["direction"] for ep in episodes).items())
                ),
                "targeted_dimensions": sorted(
                    {
                        dimension
                        for ep in eligible
                        for dimension in ep["dimensions"]
                    }
                ),
                "center_delta_applied": 0,
                "floor_delta_applied": 0,
                "selection_delta_applied": 0,
                "enactment_delta_applied": 0,
                "consent_delta_applied": 0,
                "promotion_performed": False,
            }
        except Exception:
            expected_result = None
            errors.append("decision_reconstruction_failed")

        if expected_result is not None:
            for key in (
                "result_state",
                "status",
                "eligible_episode_count",
                "unique_day_count",
                "direction_conflict_present",
                "latest_explicit_effect",
            ):
                if item[key] != expected_result[key]:
                    errors.append(key + "_mismatch")
            if item["result"] != expected_result:
                errors.append("result_payload_mismatch")
            expected_hash = self._source_hash(source, expected_result)
            if expected_hash != item["source_manifest_sha256"]:
                errors.append("source_manifest_sha256_mismatch")

        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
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
            "floor_mutated": False,
            "wall_mutated": False,
            "profile_promoted": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "ConfidenceStrengtheningUnderHoldEngine",
]
