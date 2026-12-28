"""CAP-111 FloorConfidence state projection.

FloorConfidence is confidence that the currently installed Structural FloorLevel
is real/stable. It is separate from the floor level itself and from
SettlementDensity. This engine preserves explicitly recorded upstream
floor_confidence state and its recurrence/durability provenance; it does not
invent a confidence formula or automatically move the structural floor.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from services.ingest.msc_source_tier import require_no_floor_depth_frontier


SCHEMA = "MSC-FLOOR-CONFIDENCE-1.0"
ERROR = "MSC-RC-FLOOR-CONFIDENCE-001"
PRIMARY_AUTHORITY_LAW = "AUTH-023"
AUTHORITY_LAWS = (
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


class FloorConfidenceEngine:
    """Project explicit confidence for the current installed structural floor."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS floor_confidence_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    node_key TEXT NOT NULL,
                    coordinate_key TEXT NOT NULL,
                    history_snapshot_ids_json TEXT NOT NULL,
                    installed_floor_json TEXT NOT NULL,
                    floor_snapshot_id TEXT,
                    confidence_snapshot_id TEXT,
                    floor_confidence_json TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(floor_snapshot_id) REFERENCES snapshots(snapshot_id),
                    FOREIGN KEY(confidence_snapshot_id) REFERENCES snapshots(snapshot_id)
                );
                CREATE INDEX IF NOT EXISTS idx_floor_confidence
                    ON floor_confidence_evaluations(
                        relation_id,node_key,coordinate_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _decode(value: Any, default: Any) -> Any:
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-111",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "2026-09-17 Architecture Refinement Addendum",
            "source_packet": "settlement review",
            "source_semantic": "recurrence + durability",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/FloorModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "floor_confidence_means_installed_baseline_real_stable": True,
            "floor_level_equals_floor_confidence": False,
            "floor_confidence_equals_settlement_density": False,
            "floor_confidence_automatically_moves_floor": False,
            "settlement_density_automatically_moves_floor": False,
            "single_large_event_automatically_strengthens_confidence": False,
            "single_same_day_excursion_automatically_strengthens_confidence": False,
            "recurrence_durability_formula_invented_here": False,
            "missing_confidence_inferred_from_live_value": False,
            "missing_confidence_inferred_from_repetition": False,
            "missing_confidence_inferred_from_settlement_density": False,
            "confidence_before_new_floor_carries_to_new_floor": False,
            "evaluation_creates_floor_candidate": False,
            "evaluation_promotes_floor_candidate": False,
            "evaluation_mutates_floor_level": False,
            "evaluation_mutates_snapshot": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "historical_snapshot_rewritten": False,
            "source_horizon_disclosure_preserved": True,
            "historical_live_lane_preserved": True,
            "transaction_143_settlement_density_implemented_here": False,
        }

    def _snapshot_lane(
        self,
        relation_id: str,
        snapshot_id: str,
        kind: str,
    ) -> tuple[str, Any]:
        migration = None
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM relational_migration_wall_snapshots
                WHERE snapshot_id=? AND relation_id=?
                """,
                (snapshot_id, relation_id),
            ).fetchone()
        if row is not None:
            migration = dict(row)
            migration["usable_as_current_seed"] = bool(
                migration["usable_as_current_seed"]
            )
            migration["metadata"] = self._decode(
                migration.pop("metadata_json"),
                {},
            )
            if (
                migration["state_role"] == "current_authoritative_seed"
                and migration["usable_as_current_seed"]
            ):
                return "migration_current_authoritative_seed", migration
            return "historical_migration_snapshot", migration

        lane = {
            "live": "native_live_snapshot",
            "eod": "native_eod_snapshot",
            "post_event": "native_post_event_snapshot",
            "pre_event": "native_pre_event_snapshot",
            "baseline": "native_baseline_snapshot",
        }.get(str(kind or "").strip().lower(), "native_snapshot")
        return lane, migration

    def _snapshot_manifest(
        self,
        *,
        relation_id: str,
        snapshot_id: str,
    ) -> dict[str, Any]:
        snapshot = self.store.get_snapshot(snapshot_id)
        if snapshot.get("relation_id") != relation_id:
            raise ValueError(ERROR + ": snapshot does not belong to relation")
        lane, migration = self._snapshot_lane(
            relation_id,
            snapshot_id,
            str(snapshot.get("snapshot_kind") or ""),
        )
        return {
            "snapshot_id": snapshot["snapshot_id"],
            "relation_id": snapshot["relation_id"],
            "snapshot_kind": snapshot["snapshot_kind"],
            "as_of_time": snapshot["as_of_time"],
            "model_epoch": snapshot["model_epoch"],
            "architecture_version": snapshot["architecture_version"],
            "measurement_architecture": snapshot["measurement_architecture"],
            "parent_snapshot_id": snapshot["parent_snapshot_id"],
            "event_id": snapshot["event_id"],
            "immutable": bool(snapshot["immutable"]),
            "note": snapshot["note"],
            "created_at": snapshot["created_at"],
            "coordinates": [
                dict(item)
                for item in (snapshot.get("coordinates") or [])
            ],
            "state_lane": lane,
            "migration_lineage": migration,
        }

    @staticmethod
    def _time_key(item: dict[str, Any]) -> tuple[float, str, str]:
        raw = str(item.get("as_of_time") or "")
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            stamp = parsed.astimezone(timezone.utc).timestamp()
        except (TypeError, ValueError, OverflowError):
            stamp = float("-inf")
        return (
            stamp,
            str(item.get("created_at") or ""),
            str(item.get("snapshot_id") or ""),
        )

    @staticmethod
    def _target_coordinate(
        snapshot: dict[str, Any],
        *,
        node_key: str,
        coordinate_key: str,
    ) -> dict[str, Any] | None:
        for coordinate in snapshot.get("coordinates") or []:
            if (
                str(coordinate.get("node_key") or "").strip().upper() == node_key
                and str(coordinate.get("coordinate_key") or "").strip().lower()
                == coordinate_key
            ):
                return dict(coordinate)
        return None

    def _normalize_history(
        self,
        *,
        relation_id: str,
        history_snapshot_ids: list[str] | None,
    ) -> list[dict[str, Any]]:
        if history_snapshot_ids is None:
            history_snapshot_ids = []
        if not isinstance(history_snapshot_ids, list):
            raise ValueError(ERROR + ": history_snapshot_ids must be a list")
        ids: list[str] = []
        for raw in history_snapshot_ids:
            snapshot_id = self._clean(raw, 300)
            if snapshot_id and snapshot_id not in ids:
                ids.append(snapshot_id)
        manifests = [
            self._snapshot_manifest(
                relation_id=relation_id,
                snapshot_id=snapshot_id,
            )
            for snapshot_id in ids
        ]
        return sorted(manifests, key=self._time_key)

    @staticmethod
    def _numeric_confidence(value: Any) -> float | None:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(ERROR + ": floor_confidence must be numeric")
        numeric = float(value)
        if numeric < 0.0 or numeric > 1.0:
            raise ValueError(ERROR + ": floor_confidence must be within 0..1")
        return numeric

    @classmethod
    def _project_state(
        cls,
        history: list[dict[str, Any]],
        *,
        node_key: str,
        coordinate_key: str,
    ) -> dict[str, Any]:
        installed_floor: Any = None
        floor_snapshot: dict[str, Any] | None = None
        confidence: float | None = None
        confidence_snapshot: dict[str, Any] | None = None
        confidence_coordinate: dict[str, Any] | None = None
        floor_transitions = 0
        explicit_confidence_records = 0
        unbound_confidence_records = 0

        for snapshot in history:
            coordinate = cls._target_coordinate(
                snapshot,
                node_key=node_key,
                coordinate_key=coordinate_key,
            )
            if coordinate is None:
                continue

            explicit_floor = coordinate.get("floor_value")
            if explicit_floor is not None:
                if installed_floor is None or explicit_floor != installed_floor:
                    installed_floor = explicit_floor
                    floor_snapshot = snapshot
                    confidence = None
                    confidence_snapshot = None
                    confidence_coordinate = None
                    floor_transitions += 1
                else:
                    floor_snapshot = snapshot

            raw_confidence = coordinate.get("floor_confidence")
            if raw_confidence is not None:
                normalized = cls._numeric_confidence(raw_confidence)
                explicit_confidence_records += 1
                if installed_floor is None:
                    unbound_confidence_records += 1
                else:
                    confidence = normalized
                    confidence_snapshot = snapshot
                    confidence_coordinate = coordinate

        return {
            "installed_floor": installed_floor,
            "floor_snapshot": floor_snapshot,
            "floor_confidence": confidence,
            "confidence_snapshot": confidence_snapshot,
            "confidence_coordinate": confidence_coordinate,
            "floor_transition_count": floor_transitions,
            "explicit_confidence_record_count": explicit_confidence_records,
            "unbound_confidence_record_count": unbound_confidence_records,
        }

    @staticmethod
    def _result(
        installed_floor: Any,
        floor_confidence: float | None,
    ) -> tuple[str, str]:
        if installed_floor is None:
            return "UNKNOWN_NO_INSTALLED_STRUCTURAL_FLOOR", "UNKNOWN_NO_DATA"
        if floor_confidence is None:
            return "UNKNOWN_NO_FLOOR_CONFIDENCE", "UNKNOWN_NO_DATA"
        return "FLOOR_CONFIDENCE_RESOLVED", "STATE_RESOLVED"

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
        item["history_snapshot_ids"] = json.loads(
            item.pop("history_snapshot_ids_json")
        )
        item["installed_floor"] = json.loads(
            item.pop("installed_floor_json")
        )
        item["floor_confidence"] = json.loads(
            item.pop("floor_confidence_json")
        )
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/FloorModel"
        item["floor_level_mutated"] = False
        item["snapshot_mutated"] = False
        item["relationship_state_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        node_key: str,
        coordinate_key: str,
        history_snapshot_ids: list[str] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        node_key = self._clean(node_key, 100).upper()
        coordinate_key = self._clean(coordinate_key, 100).lower()
        if not relation_id or not node_key or not coordinate_key:
            raise ValueError(
                ERROR
                + ": relation_id, node_key, and coordinate_key are required"
            )
        require_no_floor_depth_frontier(node_key, coordinate_key)
        self.store.get_relation(relation_id)
        history = self._normalize_history(
            relation_id=relation_id,
            history_snapshot_ids=history_snapshot_ids,
        )
        projected = self._project_state(
            history,
            node_key=node_key,
            coordinate_key=coordinate_key,
        )
        installed_floor = projected["installed_floor"]
        floor_confidence = projected["floor_confidence"]
        floor_snapshot = projected["floor_snapshot"]
        confidence_snapshot = projected["confidence_snapshot"]
        confidence_coordinate = projected["confidence_coordinate"]
        result_state, status = self._result(
            installed_floor,
            floor_confidence,
        )
        ordered_ids = [
            str(snapshot["snapshot_id"])
            for snapshot in history
        ]
        floor_snapshot_id = (
            str(floor_snapshot["snapshot_id"])
            if floor_snapshot is not None
            else None
        )
        confidence_snapshot_id = (
            str(confidence_snapshot["snapshot_id"])
            if confidence_snapshot is not None
            else None
        )
        source_manifest = {
            "state_history": history,
            "installed_floor_snapshot": floor_snapshot,
            "confidence_snapshot": confidence_snapshot,
            "confidence_coordinate": confidence_coordinate,
            "projection": {
                "semantic": "FloorConfidence",
                "target_node_key": node_key,
                "target_coordinate_key": coordinate_key,
                "history_order": "oldest_to_newest_by_source_as_of_time",
                "installed_floor": installed_floor,
                "floor_snapshot_id": floor_snapshot_id,
                "floor_confidence": floor_confidence,
                "confidence_snapshot_id": confidence_snapshot_id,
                "floor_transition_count": projected[
                    "floor_transition_count"
                ],
                "explicit_confidence_record_count": projected[
                    "explicit_confidence_record_count"
                ],
                "unbound_confidence_record_count": projected[
                    "unbound_confidence_record_count"
                ],
                "confidence_bound_only_after_floor_exists": True,
                "confidence_reset_when_floor_value_changes": True,
                "same_floor_confidence_can_update_without_floor_delta": True,
                "recurrence_durability_used_only_as_upstream_provenance": True,
                "recurrence_durability_formula_applied": False,
                "live_value_used_to_infer_confidence": False,
                "settlement_density_used_to_infer_confidence": False,
                "same_day_excursion_used_to_infer_confidence": False,
                "single_event_used_to_infer_confidence": False,
                "floor_level_movement_applied": False,
                "floor_candidate_created": False,
                "floor_candidate_promoted": False,
                "formal_selection_inference_applied": False,
                "enactment_inference_applied": False,
                "relationship_title_inference_applied": False,
                "gate_inference_applied": False,
                "consent_inference_applied": False,
                "snapshot_rewritten": False,
                "relationship_state_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            {
                "relation_id": relation_id,
                "node_key": node_key,
                "coordinate_key": coordinate_key,
                "history_snapshot_ids": ordered_ids,
                "installed_floor": installed_floor,
                "floor_snapshot_id": floor_snapshot_id,
                "confidence_snapshot_id": confidence_snapshot_id,
                "floor_confidence": floor_confidence,
                "result_state": result_state,
                "status": status,
                "source_manifest": source_manifest,
            }
        )
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM floor_confidence_evaluations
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

        evaluation_id = "rel-floor-confidence-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO floor_confidence_evaluations(
                    evaluation_id,relation_id,node_key,coordinate_key,
                    history_snapshot_ids_json,installed_floor_json,
                    floor_snapshot_id,confidence_snapshot_id,
                    floor_confidence_json,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    node_key,
                    coordinate_key,
                    _json(ordered_ids),
                    _json(installed_floor),
                    floor_snapshot_id,
                    confidence_snapshot_id,
                    _json(floor_confidence),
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
                SELECT * FROM floor_confidence_evaluations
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
                SELECT * FROM floor_confidence_evaluations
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
                SELECT * FROM floor_confidence_evaluations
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
        history = source.get("state_history")
        floor_snapshot = source.get("installed_floor_snapshot")
        confidence_snapshot = source.get("confidence_snapshot")
        confidence_coordinate = source.get("confidence_coordinate")
        projection = source.get("projection")
        if not isinstance(history, list):
            errors.append("state_history_manifest_not_list")
            history = []
        if floor_snapshot is not None and not isinstance(
            floor_snapshot,
            dict,
        ):
            errors.append("installed_floor_snapshot_not_object")
            floor_snapshot = None
        if confidence_snapshot is not None and not isinstance(
            confidence_snapshot,
            dict,
        ):
            errors.append("confidence_snapshot_not_object")
            confidence_snapshot = None
        if confidence_coordinate is not None and not isinstance(
            confidence_coordinate,
            dict,
        ):
            errors.append("confidence_coordinate_not_object")
            confidence_coordinate = None
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object")
            projection = {}

        expected_history = sorted(
            [
                snapshot
                for snapshot in history
                if isinstance(snapshot, dict)
            ],
            key=self._time_key,
        )
        expected_ids = [
            str(snapshot.get("snapshot_id") or "")
            for snapshot in expected_history
        ]
        if item["history_snapshot_ids"] != expected_ids:
            errors.append("history_snapshot_ids_mismatch")
        for snapshot in expected_history:
            if snapshot.get("relation_id") != item["relation_id"]:
                errors.append("history_snapshot_relation_mismatch")
                break

        projected = self._project_state(
            expected_history,
            node_key=item["node_key"],
            coordinate_key=item["coordinate_key"],
        )
        expected_floor = projected["installed_floor"]
        expected_confidence = projected["floor_confidence"]
        expected_floor_snapshot = projected["floor_snapshot"]
        expected_confidence_snapshot = projected["confidence_snapshot"]
        expected_confidence_coordinate = projected["confidence_coordinate"]
        expected_floor_id = (
            str(expected_floor_snapshot.get("snapshot_id"))
            if expected_floor_snapshot is not None
            else None
        )
        expected_confidence_id = (
            str(expected_confidence_snapshot.get("snapshot_id"))
            if expected_confidence_snapshot is not None
            else None
        )
        expected_result, expected_status = self._result(
            expected_floor,
            expected_confidence,
        )

        if item["installed_floor"] != expected_floor:
            errors.append("installed_floor_mismatch")
        if item["floor_snapshot_id"] != expected_floor_id:
            errors.append("floor_snapshot_id_mismatch")
        if item["confidence_snapshot_id"] != expected_confidence_id:
            errors.append("confidence_snapshot_id_mismatch")
        if item["floor_confidence"] != expected_confidence:
            errors.append("floor_confidence_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if floor_snapshot != expected_floor_snapshot:
            errors.append("installed_floor_snapshot_mismatch")
        if confidence_snapshot != expected_confidence_snapshot:
            errors.append("confidence_snapshot_mismatch")
        if confidence_coordinate != expected_confidence_coordinate:
            errors.append("confidence_coordinate_mismatch")
        if projection.get("semantic") != "FloorConfidence":
            errors.append("semantic_mismatch")
        if projection.get("target_node_key") != item["node_key"]:
            errors.append("target_node_key_mismatch")
        if projection.get("target_coordinate_key") != item["coordinate_key"]:
            errors.append("target_coordinate_key_mismatch")
        if projection.get("installed_floor") != expected_floor:
            errors.append("projection_installed_floor_mismatch")
        if projection.get("floor_confidence") != expected_confidence:
            errors.append("projection_floor_confidence_mismatch")
        if projection.get("floor_transition_count") != projected[
            "floor_transition_count"
        ]:
            errors.append("floor_transition_count_mismatch")
        if projection.get("explicit_confidence_record_count") != projected[
            "explicit_confidence_record_count"
        ]:
            errors.append("explicit_confidence_record_count_mismatch")
        if projection.get("unbound_confidence_record_count") != projected[
            "unbound_confidence_record_count"
        ]:
            errors.append("unbound_confidence_record_count_mismatch")

        for key in (
            "recurrence_durability_formula_applied",
            "live_value_used_to_infer_confidence",
            "settlement_density_used_to_infer_confidence",
            "same_day_excursion_used_to_infer_confidence",
            "single_event_used_to_infer_confidence",
            "floor_level_movement_applied",
            "floor_candidate_created",
            "floor_candidate_promoted",
            "formal_selection_inference_applied",
            "enactment_inference_applied",
            "relationship_title_inference_applied",
            "gate_inference_applied",
            "consent_inference_applied",
            "snapshot_rewritten",
            "relationship_state_rewritten",
        ):
            if projection.get(key) is not False:
                errors.append(key + "_claim")
        if projection.get("confidence_bound_only_after_floor_exists") is not True:
            errors.append("confidence_floor_binding_claim")
        if projection.get("confidence_reset_when_floor_value_changes") is not True:
            errors.append("confidence_reset_claim")
        if projection.get("same_floor_confidence_can_update_without_floor_delta") is not True:
            errors.append("confidence_update_without_floor_delta_claim")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            {
                "relation_id": item["relation_id"],
                "node_key": item["node_key"],
                "coordinate_key": item["coordinate_key"],
                "history_snapshot_ids": item["history_snapshot_ids"],
                "installed_floor": item["installed_floor"],
                "floor_snapshot_id": item["floor_snapshot_id"],
                "confidence_snapshot_id": item["confidence_snapshot_id"],
                "floor_confidence": item["floor_confidence"],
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
            "snapshot_mutated": False,
            "relationship_state_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "FloorConfidenceEngine",
]
