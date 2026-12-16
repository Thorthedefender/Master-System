"""CAP-110 Structural FloorLevel state projection.

FloorLevel is the installed durable baseline, not the current live value,
FloorConfidence, or SettlementDensity. This engine reads explicit same-relation
snapshot history and projects the latest explicitly installed floor_value for
one coordinate without calculating a new floor from live excursions.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from services.ingest.msc_source_tier import require_no_floor_depth_frontier


SCHEMA = "MSC-STRUCTURAL-FLOOR-LEVEL-1.0"
ERROR = "MSC-RC-STRUCTURAL-FLOOR-LEVEL-001"
PRIMARY_AUTHORITY_LAW = "AUTH-023"
AUTHORITY_LAWS = (
    "AUTH-020",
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


class StructuralFloorLevelEngine:
    """Project an explicitly installed structural floor from state history."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS structural_floor_level_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    node_key TEXT NOT NULL,
                    coordinate_key TEXT NOT NULL,
                    history_snapshot_ids_json TEXT NOT NULL,
                    selected_snapshot_id TEXT,
                    floor_level_json TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(selected_snapshot_id) REFERENCES snapshots(snapshot_id)
                );
                CREATE INDEX IF NOT EXISTS idx_structural_floor_level
                    ON structural_floor_level_evaluations(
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
            "source_capability": "CAP-110",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "R/S Wall; 2026-09-17 Architecture Refinement Addendum",
            "source_packet": "EOD/settlement review",
            "source_semantic": "state history",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/FloorModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "floor_level_is_installed_durable_baseline": True,
            "floor_level_equals_live_value": False,
            "floor_level_equals_floor_confidence": False,
            "floor_level_equals_settlement_density": False,
            "single_large_event_automatically_moves_floor": False,
            "same_day_excursion_automatically_moves_floor": False,
            "high_live_value_promotes_floor": False,
            "missing_floor_erases_prior_installed_floor": False,
            "floor_confidence_promotes_floor_level": False,
            "settlement_density_promotes_floor_level": False,
            "evaluation_creates_floor_candidate": False,
            "evaluation_promotes_floor_candidate": False,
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
            "transaction_142_floor_confidence_implemented_here": False,
            "transaction_143_settlement_density_implemented_here": False,
        }

    def _snapshot_lane(self, relation_id: str, snapshot_id: str, kind: str) -> tuple[str, Any]:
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
    def _select_floor(
        history: list[dict[str, Any]],
        *,
        node_key: str,
        coordinate_key: str,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, int]:
        selected_snapshot = None
        selected_coordinate = None
        explicit_floor_records = 0
        for snapshot in history:
            coordinate = StructuralFloorLevelEngine._target_coordinate(
                snapshot,
                node_key=node_key,
                coordinate_key=coordinate_key,
            )
            if coordinate is None:
                continue
            if coordinate.get("floor_value") is None:
                continue
            explicit_floor_records += 1
            selected_snapshot = snapshot
            selected_coordinate = coordinate
        return selected_snapshot, selected_coordinate, explicit_floor_records

    @staticmethod
    def _result(selected_coordinate: dict[str, Any] | None) -> tuple[str, str]:
        if selected_coordinate is None:
            return "UNKNOWN_NO_INSTALLED_STRUCTURAL_FLOOR", "UNKNOWN_NO_DATA"
        return "STRUCTURAL_FLOOR_LEVEL_RESOLVED", "STATE_RESOLVED"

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
        item["floor_level"] = json.loads(item.pop("floor_level_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/FloorModel"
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
        selected_snapshot, selected_coordinate, explicit_count = (
            self._select_floor(
                history,
                node_key=node_key,
                coordinate_key=coordinate_key,
            )
        )
        result_state, status = self._result(selected_coordinate)
        floor_level = (
            selected_coordinate.get("floor_value")
            if selected_coordinate is not None
            else None
        )
        selected_snapshot_id = (
            selected_snapshot.get("snapshot_id")
            if selected_snapshot is not None
            else None
        )
        ordered_ids = [
            str(snapshot["snapshot_id"])
            for snapshot in history
        ]
        latest_history_snapshot_id = (
            ordered_ids[-1]
            if ordered_ids
            else None
        )
        selected_is_latest_history_snapshot = bool(
            selected_snapshot_id
            and selected_snapshot_id == latest_history_snapshot_id
        )
        source_manifest = {
            "state_history": history,
            "selected_floor_snapshot": selected_snapshot,
            "selected_floor_coordinate": selected_coordinate,
            "projection": {
                "semantic": "Structural FloorLevel",
                "target_node_key": node_key,
                "target_coordinate_key": coordinate_key,
                "history_order": "oldest_to_newest_by_source_as_of_time",
                "latest_history_snapshot_id": latest_history_snapshot_id,
                "selected_snapshot_id": selected_snapshot_id,
                "selected_is_latest_history_snapshot": (
                    selected_is_latest_history_snapshot
                ),
                "explicit_floor_record_count": explicit_count,
                "floor_level": floor_level,
                "floor_level_from_explicit_floor_value": (
                    selected_coordinate is not None
                ),
                "prior_installed_floor_carried_across_later_missing_floor": bool(
                    selected_snapshot_id
                    and latest_history_snapshot_id
                    and selected_snapshot_id != latest_history_snapshot_id
                ),
                "live_value_used_to_calculate_floor": False,
                "upper_value_used_to_calculate_floor": False,
                "floor_confidence_used_to_calculate_floor": False,
                "settlement_density_used_to_calculate_floor": False,
                "same_day_excursion_floor_promotion_applied": False,
                "single_event_floor_promotion_applied": False,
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
                "selected_snapshot_id": selected_snapshot_id,
                "floor_level": floor_level,
                "result_state": result_state,
                "status": status,
                "source_manifest": source_manifest,
            }
        )
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM structural_floor_level_evaluations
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

        evaluation_id = "rel-structural-floor-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO structural_floor_level_evaluations(
                    evaluation_id,relation_id,node_key,coordinate_key,
                    history_snapshot_ids_json,selected_snapshot_id,
                    floor_level_json,result_state,status,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    node_key,
                    coordinate_key,
                    _json(ordered_ids),
                    selected_snapshot_id,
                    _json(floor_level),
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
                SELECT * FROM structural_floor_level_evaluations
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
                SELECT * FROM structural_floor_level_evaluations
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
                SELECT * FROM structural_floor_level_evaluations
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
        selected_snapshot = source.get("selected_floor_snapshot")
        selected_coordinate = source.get("selected_floor_coordinate")
        projection = source.get("projection")
        if not isinstance(history, list):
            errors.append("state_history_manifest_not_list")
            history = []
        if selected_snapshot is not None and not isinstance(selected_snapshot, dict):
            errors.append("selected_floor_snapshot_not_object")
            selected_snapshot = None
        if selected_coordinate is not None and not isinstance(selected_coordinate, dict):
            errors.append("selected_floor_coordinate_not_object")
            selected_coordinate = None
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

        expected_snapshot, expected_coordinate, expected_count = (
            self._select_floor(
                expected_history,
                node_key=item["node_key"],
                coordinate_key=item["coordinate_key"],
            )
        )
        expected_selected_id = (
            expected_snapshot.get("snapshot_id")
            if expected_snapshot is not None
            else None
        )
        expected_floor = (
            expected_coordinate.get("floor_value")
            if expected_coordinate is not None
            else None
        )
        expected_result, expected_status = self._result(expected_coordinate)

        if item["selected_snapshot_id"] != expected_selected_id:
            errors.append("selected_snapshot_id_mismatch")
        if item["floor_level"] != expected_floor:
            errors.append("floor_level_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if selected_snapshot != expected_snapshot:
            errors.append("selected_floor_snapshot_mismatch")
        if selected_coordinate != expected_coordinate:
            errors.append("selected_floor_coordinate_mismatch")
        if projection.get("semantic") != "Structural FloorLevel":
            errors.append("semantic_mismatch")
        if projection.get("target_node_key") != item["node_key"]:
            errors.append("target_node_key_mismatch")
        if projection.get("target_coordinate_key") != item["coordinate_key"]:
            errors.append("target_coordinate_key_mismatch")
        if projection.get("explicit_floor_record_count") != expected_count:
            errors.append("explicit_floor_record_count_mismatch")
        if projection.get("floor_level") != expected_floor:
            errors.append("projection_floor_level_mismatch")
        if (
            projection.get("floor_level_from_explicit_floor_value")
            is not (expected_coordinate is not None)
        ):
            errors.append("explicit_floor_binding_mismatch")

        for key in (
            "live_value_used_to_calculate_floor",
            "upper_value_used_to_calculate_floor",
            "floor_confidence_used_to_calculate_floor",
            "settlement_density_used_to_calculate_floor",
            "same_day_excursion_floor_promotion_applied",
            "single_event_floor_promotion_applied",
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
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            {
                "relation_id": item["relation_id"],
                "node_key": item["node_key"],
                "coordinate_key": item["coordinate_key"],
                "history_snapshot_ids": item["history_snapshot_ids"],
                "selected_snapshot_id": item["selected_snapshot_id"],
                "floor_level": item["floor_level"],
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
            "snapshot_mutated": False,
            "relationship_state_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "StructuralFloorLevelEngine",
]
