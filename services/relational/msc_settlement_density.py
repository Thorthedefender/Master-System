"""CAP-112 SettlementDensity state projection.

SettlementDensity tracks accumulating same-direction material from independent
episodes beneath the live state. It is distinct from Structural FloorLevel and
FloorConfidence. This engine preserves explicit upstream density assessments
and the independent/cross-day episode structure that supports them; it does not
invent a universal episode-count-to-density formula or promote the floor.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from collections import Counter
from datetime import date, datetime, timezone
from typing import Any


SCHEMA = "MSC-SETTLEMENT-DENSITY-1.0"
ERROR = "MSC-RC-SETTLEMENT-DENSITY-001"
PRIMARY_AUTHORITY_LAW = "AUTH-023"
AUTHORITY_LAWS = (
    "AUTH-001",
    "AUTH-002",
    "AUTH-003",
    "AUTH-020",
    "AUTH-021",
    "AUTH-023",
    "AUTH-024",
    "AUTH-025",
    "AUTH-026",
    "AUTH-027",
    "AUTH-028",
    "AUTH-030",
    "AUTH-032",
    "AUTH-034",
    "AUTH-035",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
)


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SettlementDensityEngine:
    """Project explicit settlement density over independent episode evidence."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS settlement_density_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    subject_key TEXT NOT NULL,
                    target_direction_key TEXT NOT NULL,
                    independent_episodes_json TEXT NOT NULL,
                    settlement_density_json TEXT NOT NULL,
                    density_source_episode_id TEXT,
                    target_episode_count INTEGER NOT NULL,
                    target_unique_day_count INTEGER NOT NULL,
                    cross_day_recurrence INTEGER NOT NULL,
                    direction_conflict_present INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_settlement_density
                    ON settlement_density_evaluations(
                        relation_id,subject_key,target_direction_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-112",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "2026-09-17 Architecture Refinement Addendum",
            "source_packet": "cross-day recurrence",
            "source_semantic": "independent episodes",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/SettlementModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "settlement_density_tracks_accumulating_material": True,
            "settlement_density_requires_independent_episode_identity": True,
            "settlement_density_can_rise_with_floor_delta_zero": True,
            "floor_level_equals_settlement_density": False,
            "floor_confidence_equals_settlement_density": False,
            "single_large_event_automatically_moves_floor": False,
            "single_episode_automatically_moves_floor": False,
            "same_day_turn_volume_counts_as_cross_day_recurrence": False,
            "episode_count_to_density_formula_invented_here": False,
            "cross_day_count_to_density_formula_invented_here": False,
            "missing_density_inferred_from_episode_count": False,
            "missing_density_inferred_from_live_value": False,
            "missing_density_inferred_from_floor_confidence": False,
            "direction_conflict_collapsed": False,
            "evaluation_mutates_floor_level": False,
            "evaluation_mutates_floor_confidence": False,
            "evaluation_creates_floor_candidate": False,
            "evaluation_promotes_floor_candidate": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "transaction_144_frontier_model_implemented_here": False,
        }

    @classmethod
    def _normalize_episode(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every independent episode must be an object")
        episode_id = cls._clean(raw.get("episode_id"), 300)
        independence_key = cls._clean(raw.get("independence_key"), 300)
        episode_day = cls._clean(raw.get("episode_day"), 20)
        direction_key = cls._clean(raw.get("direction_key"), 300)
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        if not all(
            (
                episode_id,
                independence_key,
                episode_day,
                direction_key,
                source_ref,
                source_tier,
            )
        ):
            raise ValueError(
                ERROR
                + ": episode_id, independence_key, episode_day, direction_key, "
                + "source_ref, and source_tier are required"
            )
        try:
            parsed_day = date.fromisoformat(episode_day)
        except ValueError as exc:
            raise ValueError(ERROR + ": episode_day must be YYYY-MM-DD") from exc

        density_present = "settlement_density" in raw
        density = raw.get("settlement_density")
        if density_present and density is None:
            density_present = False

        return {
            "episode_id": episode_id,
            "independence_key": independence_key,
            "episode_day": parsed_day.isoformat(),
            "observed_at": observed_at or None,
            "direction_key": direction_key,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "settlement_density_present": bool(density_present),
            "settlement_density": density if density_present else None,
            "note": cls._clean(raw.get("note"), 4000),
            "metadata": (
                dict(raw.get("metadata"))
                if isinstance(raw.get("metadata"), dict)
                else {}
            ),
        }

    @classmethod
    def _normalize_episodes(
        cls,
        episodes: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        if episodes is None:
            episodes = []
        if not isinstance(episodes, list):
            raise ValueError(ERROR + ": independent_episodes must be a list")

        by_id: dict[str, dict[str, Any]] = {}
        independence_owner: dict[str, str] = {}
        for raw in episodes:
            item = cls._normalize_episode(raw)
            episode_id = item["episode_id"]
            prior = by_id.get(episode_id)
            if prior is not None:
                if prior != item:
                    raise ValueError(ERROR + ": conflicting duplicate episode_id")
                continue

            independence_key = item["independence_key"]
            owner = independence_owner.get(independence_key)
            if owner is not None and owner != episode_id:
                raise ValueError(
                    ERROR
                    + ": independence_key cannot be stacked across episode ids"
                )
            independence_owner[independence_key] = episode_id
            by_id[episode_id] = item

        return sorted(
            by_id.values(),
            key=lambda item: (
                item["episode_day"],
                str(item.get("observed_at") or ""),
                item["episode_id"],
            ),
        )

    @staticmethod
    def _project(
        episodes: list[dict[str, Any]],
        *,
        target_direction_key: str,
    ) -> dict[str, Any]:
        target = [
            item
            for item in episodes
            if item["direction_key"] == target_direction_key
        ]
        density_source = None
        settlement_density = None
        for item in target:
            if item["settlement_density_present"]:
                settlement_density = item["settlement_density"]
                density_source = item

        unique_days = sorted({item["episode_day"] for item in target})
        direction_counts = dict(
            sorted(Counter(item["direction_key"] for item in episodes).items())
        )
        direction_conflict_present = bool(
            target and any(
                key != target_direction_key
                for key in direction_counts
            )
        )
        return {
            "target_episodes": target,
            "target_episode_count": len(target),
            "target_unique_days": unique_days,
            "target_unique_day_count": len(unique_days),
            "cross_day_recurrence": len(unique_days) >= 2,
            "direction_counts": direction_counts,
            "direction_conflict_present": direction_conflict_present,
            "settlement_density": settlement_density,
            "density_source_episode": density_source,
        }

    @staticmethod
    def _result(projected: dict[str, Any]) -> tuple[str, str]:
        if not projected["target_episodes"]:
            return "UNKNOWN_NO_TARGET_DIRECTION_EPISODES", "UNKNOWN_NO_DATA"
        if projected["density_source_episode"] is None:
            return "UNKNOWN_NO_SETTLEMENT_DENSITY", "UNKNOWN_NO_DATA"
        return "SETTLEMENT_DENSITY_RESOLVED", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(payload: dict[str, Any]) -> str:
        return hashlib.sha256(_json(payload).encode("utf-8")).hexdigest()

    @staticmethod
    def _fingerprint(
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["independent_episodes"] = json.loads(
            item.pop("independent_episodes_json")
        )
        item["settlement_density"] = json.loads(
            item.pop("settlement_density_json")
        )
        item["cross_day_recurrence"] = bool(item["cross_day_recurrence"])
        item["direction_conflict_present"] = bool(
            item["direction_conflict_present"]
        )
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/SettlementModel"
        item["floor_level_mutated"] = False
        item["floor_confidence_mutated"] = False
        item["relationship_state_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        subject_key: str,
        target_direction_key: str,
        independent_episodes: list[dict[str, Any]] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        subject_key = self._clean(subject_key, 300)
        target_direction_key = self._clean(target_direction_key, 300)
        if not relation_id or not subject_key or not target_direction_key:
            raise ValueError(
                ERROR
                + ": relation_id, subject_key, and target_direction_key are required"
            )
        self.store.get_relation(relation_id)
        episodes = self._normalize_episodes(independent_episodes)
        projected = self._project(
            episodes,
            target_direction_key=target_direction_key,
        )
        result_state, status = self._result(projected)
        density_source = projected["density_source_episode"]
        density_source_episode_id = (
            density_source["episode_id"]
            if density_source is not None
            else None
        )

        source_manifest = {
            "independent_episodes": episodes,
            "target_episodes": projected["target_episodes"],
            "density_source_episode": density_source,
            "projection": {
                "semantic": "SettlementDensity",
                "subject_key": subject_key,
                "target_direction_key": target_direction_key,
                "settlement_density": projected["settlement_density"],
                "density_source_episode_id": density_source_episode_id,
                "target_episode_count": projected["target_episode_count"],
                "target_unique_days": projected["target_unique_days"],
                "target_unique_day_count": projected["target_unique_day_count"],
                "cross_day_recurrence": projected["cross_day_recurrence"],
                "direction_counts": projected["direction_counts"],
                "direction_conflict_present": projected[
                    "direction_conflict_present"
                ],
                "independence_key_is_longitudinal_unit": True,
                "same_day_volume_is_not_cross_day_recurrence": True,
                "explicit_density_is_projected_not_calculated": True,
                "episode_count_to_density_formula_applied": False,
                "cross_day_count_to_density_formula_applied": False,
                "live_value_used_to_infer_density": False,
                "floor_confidence_used_to_infer_density": False,
                "direction_conflict_collapsed": False,
                "floor_level_movement_applied": False,
                "floor_confidence_movement_applied": False,
                "floor_candidate_created": False,
                "floor_candidate_promoted": False,
                "formal_selection_inference_applied": False,
                "enactment_inference_applied": False,
                "relationship_title_inference_applied": False,
                "gate_inference_applied": False,
                "consent_inference_applied": False,
                "relationship_state_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            {
                "relation_id": relation_id,
                "subject_key": subject_key,
                "target_direction_key": target_direction_key,
                "independent_episodes": episodes,
                "settlement_density": projected["settlement_density"],
                "density_source_episode_id": density_source_episode_id,
                "target_episode_count": projected["target_episode_count"],
                "target_unique_day_count": projected[
                    "target_unique_day_count"
                ],
                "cross_day_recurrence": projected["cross_day_recurrence"],
                "direction_conflict_present": projected[
                    "direction_conflict_present"
                ],
                "result_state": result_state,
                "status": status,
                "source_manifest": source_manifest,
            }
        )
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM settlement_density_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing state readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-settlement-density-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO settlement_density_evaluations(
                    evaluation_id,relation_id,subject_key,target_direction_key,
                    independent_episodes_json,settlement_density_json,
                    density_source_episode_id,target_episode_count,
                    target_unique_day_count,cross_day_recurrence,
                    direction_conflict_present,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    subject_key,
                    target_direction_key,
                    _json(episodes),
                    _json(projected["settlement_density"]),
                    density_source_episode_id,
                    projected["target_episode_count"],
                    projected["target_unique_day_count"],
                    int(projected["cross_day_recurrence"]),
                    int(projected["direction_conflict_present"]),
                    result_state,
                    status,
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
                SELECT * FROM settlement_density_evaluations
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
                SELECT * FROM settlement_density_evaluations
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
                SELECT * FROM settlement_density_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        source = item["source_manifest"]
        if not isinstance(source, dict):
            errors.append("source_manifest_not_object")
            source = {}
        episodes = source.get("independent_episodes")
        target_episodes = source.get("target_episodes")
        density_source = source.get("density_source_episode")
        projection = source.get("projection")
        if not isinstance(episodes, list):
            errors.append("independent_episodes_manifest_not_list")
            episodes = []
        if not isinstance(target_episodes, list):
            errors.append("target_episodes_manifest_not_list")
            target_episodes = []
        if density_source is not None and not isinstance(density_source, dict):
            errors.append("density_source_episode_not_object")
            density_source = None
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object")
            projection = {}

        try:
            expected_episodes = self._normalize_episodes(episodes)
        except ValueError:
            expected_episodes = []
            errors.append("independent_episode_normalization_failed")
        if item["independent_episodes"] != expected_episodes:
            errors.append("independent_episodes_mismatch")

        projected = self._project(
            expected_episodes,
            target_direction_key=item["target_direction_key"],
        )
        expected_density_source = projected["density_source_episode"]
        expected_density_source_id = (
            expected_density_source["episode_id"]
            if expected_density_source is not None
            else None
        )
        expected_result, expected_status = self._result(projected)

        if target_episodes != projected["target_episodes"]:
            errors.append("target_episodes_mismatch")
        if density_source != expected_density_source:
            errors.append("density_source_episode_mismatch")
        if item["settlement_density"] != projected["settlement_density"]:
            errors.append("settlement_density_mismatch")
        if item["density_source_episode_id"] != expected_density_source_id:
            errors.append("density_source_episode_id_mismatch")
        if item["target_episode_count"] != projected["target_episode_count"]:
            errors.append("target_episode_count_mismatch")
        if item["target_unique_day_count"] != projected[
            "target_unique_day_count"
        ]:
            errors.append("target_unique_day_count_mismatch")
        if item["cross_day_recurrence"] != projected["cross_day_recurrence"]:
            errors.append("cross_day_recurrence_mismatch")
        if item["direction_conflict_present"] != projected[
            "direction_conflict_present"
        ]:
            errors.append("direction_conflict_present_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")

        checks = {
            "semantic": "SettlementDensity",
            "subject_key": item["subject_key"],
            "target_direction_key": item["target_direction_key"],
            "settlement_density": projected["settlement_density"],
            "density_source_episode_id": expected_density_source_id,
            "target_episode_count": projected["target_episode_count"],
            "target_unique_days": projected["target_unique_days"],
            "target_unique_day_count": projected["target_unique_day_count"],
            "cross_day_recurrence": projected["cross_day_recurrence"],
            "direction_counts": projected["direction_counts"],
            "direction_conflict_present": projected[
                "direction_conflict_present"
            ],
        }
        for key, expected in checks.items():
            if projection.get(key) != expected:
                errors.append(key + "_projection_mismatch")

        for key in (
            "episode_count_to_density_formula_applied",
            "cross_day_count_to_density_formula_applied",
            "live_value_used_to_infer_density",
            "floor_confidence_used_to_infer_density",
            "direction_conflict_collapsed",
            "floor_level_movement_applied",
            "floor_confidence_movement_applied",
            "floor_candidate_created",
            "floor_candidate_promoted",
            "formal_selection_inference_applied",
            "enactment_inference_applied",
            "relationship_title_inference_applied",
            "gate_inference_applied",
            "consent_inference_applied",
            "relationship_state_rewritten",
        ):
            if projection.get(key) is not False:
                errors.append(key + "_claim")
        for key in (
            "independence_key_is_longitudinal_unit",
            "same_day_volume_is_not_cross_day_recurrence",
            "explicit_density_is_projected_not_calculated",
        ):
            if projection.get(key) is not True:
                errors.append(key + "_claim")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            {
                "relation_id": item["relation_id"],
                "subject_key": item["subject_key"],
                "target_direction_key": item["target_direction_key"],
                "independent_episodes": item["independent_episodes"],
                "settlement_density": item["settlement_density"],
                "density_source_episode_id": item["density_source_episode_id"],
                "target_episode_count": item["target_episode_count"],
                "target_unique_day_count": item["target_unique_day_count"],
                "cross_day_recurrence": item["cross_day_recurrence"],
                "direction_conflict_present": item[
                    "direction_conflict_present"
                ],
                "result_state": item["result_state"],
                "status": item["status"],
                "source_manifest": item["source_manifest"],
            }
        )
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            item["source_manifest_sha256"],
            item["metadata"],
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
            "floor_level_mutated": False,
            "floor_confidence_mutated": False,
            "relationship_state_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "SettlementDensityEngine",
]
