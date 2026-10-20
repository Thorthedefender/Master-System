"""CAP-096 CP chosen-person state projection.

Transaction 09 already imports exact reviewed Learning Thor wall coordinates into
immutable native relational snapshots. Transaction 127 exposes an explicitly
selected snapshot's exact CP.value coordinate as chosen-person state without
inventing thresholds, recalibrating CP, or rewriting the source snapshot.

Historical snapshots may be projected only through an explicit evaluation
receipt; they are never silently reinterpreted in place.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-CP-CHOSEN-PERSON-STATE-1.0"
ERROR = "MSC-RC-CP-CHOSEN-PERSON-STATE-001"
PRIMARY_AUTHORITY_LAW = "AUTH-036"
AUTHORITY_LAWS = (
    "AUTH-027",
    "AUTH-032",
    "AUTH-034",
    "AUTH-036",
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


class CPChosenPersonStateEngine:
    """Project the exact native CP coordinate as chosen-person state."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS cp_chosen_person_state_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    state_lane TEXT NOT NULL,
                    cp_value_json TEXT NOT NULL,
                    cp_live_value REAL,
                    cp_observability TEXT,
                    cp_confidence REAL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(snapshot_id) REFERENCES snapshots(snapshot_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_cp_chosen_person_state
                    ON cp_chosen_person_state_evaluations(
                        relation_id,snapshot_id,created_at DESC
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
            "source_capability": "CAP-096",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "R/S Wall",
            "source_semantic": "chosen-person/differentiation evidence",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/CoreWall",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "explicit_snapshot_binding_required": True,
            "exact_cp_coordinate_preserved": True,
            "numeric_cp_thresholds_defined_here": False,
            "numeric_cp_recalibration_performed_here": False,
            "chosen_person_state_is_relationship_title": False,
            "chosen_person_state_is_friendship_state": False,
            "chosen_person_state_is_intimacy_state": False,
            "chosen_person_state_is_romantic_state": False,
            "chosen_person_state_is_formal_selection": False,
            "chosen_person_state_is_exclusivity": False,
            "chosen_person_state_is_declared_partner_choice": False,
            "chosen_person_state_is_enactment": False,
            "chosen_person_state_is_consent": False,
            "chosen_person_state_implies_partner_selection": False,
            "missing_cp_coordinate_is_zero": False,
            "missing_cp_coordinate_is_unknown": True,
            "derived_state_can_upgrade_source_authority": False,
            "evaluation_mutates_snapshot": False,
            "evaluation_mutates_cp_coordinate": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "historical_snapshot_rewritten": False,
            "historical_projection_requires_explicit_receipt": True,
            "old_snapshot_silently_reinterpreted": False,
            "source_horizon_disclosure_preserved": True,
            "historical_live_lane_preserved": True,
            "transaction_128_aff_state_implemented_here": False,
        }

    def _load_snapshot(
        self,
        *,
        relation_id: str,
        snapshot_id: str,
    ) -> tuple[dict[str, Any], dict[str, Any] | None, str]:
        snapshot = self.store.get_snapshot(snapshot_id)
        if snapshot.get("relation_id") != relation_id:
            raise ValueError(ERROR + ": snapshot does not belong to relation")

        cp_coordinates = [
            coordinate
            for coordinate in snapshot.get("coordinates") or []
            if str(coordinate.get("node_key") or "").upper() == "CP"
            and str(coordinate.get("coordinate_key") or "").lower() == "value"
        ]
        if len(cp_coordinates) > 1:
            raise ValueError(ERROR + ": snapshot contains ambiguous CP.value state")
        coordinate = cp_coordinates[0] if cp_coordinates else None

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
                lane = "migration_current_authoritative_seed"
            else:
                lane = "historical_migration_snapshot"
        else:
            kind = self._clean(snapshot.get("snapshot_kind"), 80).lower()
            lane = {
                "live": "native_live_snapshot",
                "eod": "native_eod_snapshot",
                "post_event": "native_post_event_snapshot",
                "pre_event": "native_pre_event_snapshot",
                "baseline": "native_baseline_snapshot",
            }.get(kind, "native_snapshot")

        snapshot_manifest = {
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
            "cp_coordinate": coordinate,
            "migration_lineage": migration,
        }
        return snapshot_manifest, coordinate, lane

    @staticmethod
    def _result(
        coordinate: dict[str, Any] | None,
    ) -> tuple[str, str]:
        if coordinate is None:
            return "UNKNOWN_NO_CP_COORDINATE", "UNKNOWN_NO_DATA"
        return "CP_EXACT_CHOSEN_PERSON_STATE_RESOLVED", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        snapshot_id: str,
        state_lane: str,
        cp_value: Any,
        result_state: str,
        status: str,
        snapshot_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "snapshot_id": snapshot_id,
                    "state_lane": state_lane,
                    "cp_value": cp_value,
                    "result_state": result_state,
                    "status": status,
                    "snapshot_manifest": snapshot_manifest,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _fingerprint(
        *,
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
        item["cp_value"] = json.loads(item.pop("cp_value_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/CoreWall"
        item["snapshot_mutated"] = False
        item["coordinate_recalibrated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        snapshot_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        snapshot_id = self._clean(snapshot_id, 300)
        if not all((relation_id, snapshot_id)):
            raise ValueError(
                ERROR + ": relation_id and snapshot_id are required"
            )
        self.store.get_relation(relation_id)
        snapshot, coordinate, lane = self._load_snapshot(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
        )
        result_state, status = self._result(coordinate)
        cp_value = coordinate.get("value") if coordinate is not None else None
        cp_live_value = (
            coordinate.get("live_value") if coordinate is not None else None
        )
        cp_observability = (
            self._clean(coordinate.get("observability"), 80)
            if coordinate is not None
            else None
        )
        cp_confidence = (
            coordinate.get("confidence") if coordinate is not None else None
        )
        source_manifest = {
            "snapshot": snapshot,
            "projection": {
                "semantic": "chosen-person/differentiation",
                "node_key": "CP",
                "coordinate_key": "value",
                "state_lane": lane,
                "explicit_projection": True,
                "thresholding_applied": False,
                "calibration_applied": False,
                "snapshot_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
            state_lane=lane,
            cp_value=cp_value,
            result_state=result_state,
            status=status,
            snapshot_manifest=snapshot,
        )
        fingerprint = self._fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM cp_chosen_person_state_evaluations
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

        evaluation_id = "rel-cp-chosen-person-state-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO cp_chosen_person_state_evaluations(
                    evaluation_id,relation_id,snapshot_id,state_lane,
                    cp_value_json,cp_live_value,cp_observability,cp_confidence,
                    result_state,status,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    snapshot_id,
                    lane,
                    _json(cp_value),
                    cp_live_value,
                    cp_observability,
                    cp_confidence,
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
                SELECT * FROM cp_chosen_person_state_evaluations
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
                SELECT * FROM cp_chosen_person_state_evaluations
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
                SELECT * FROM cp_chosen_person_state_evaluations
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
        snapshot = source.get("snapshot")
        projection = source.get("projection")
        if not isinstance(snapshot, dict):
            errors.append("snapshot_manifest_not_object")
            snapshot = {}
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object")
            projection = {}

        if snapshot.get("snapshot_id") != item["snapshot_id"]:
            errors.append("snapshot_id_mismatch")
        if snapshot.get("relation_id") != item["relation_id"]:
            errors.append("snapshot_relation_mismatch")
        if projection.get("semantic") != "chosen-person/differentiation":
            errors.append("chosen_person_semantic_mismatch")
        if projection.get("node_key") != "CP":
            errors.append("node_key_mismatch")
        if projection.get("coordinate_key") != "value":
            errors.append("coordinate_key_mismatch")
        if projection.get("state_lane") != item["state_lane"]:
            errors.append("state_lane_mismatch")
        if projection.get("explicit_projection") is not True:
            errors.append("projection_not_explicit")
        if projection.get("thresholding_applied") is not False:
            errors.append("unexpected_thresholding")
        if projection.get("calibration_applied") is not False:
            errors.append("unexpected_calibration")
        if projection.get("snapshot_rewritten") is not False:
            errors.append("snapshot_rewrite_claim")

        coordinate = snapshot.get("cp_coordinate")
        if coordinate is not None and not isinstance(coordinate, dict):
            errors.append("cp_coordinate_not_object")
            coordinate = None
        expected_result, expected_status = self._result(coordinate)
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        expected_value = (
            coordinate.get("value") if isinstance(coordinate, dict) else None
        )
        if item["cp_value"] != expected_value:
            errors.append("cp_value_mismatch")
        expected_live = (
            coordinate.get("live_value")
            if isinstance(coordinate, dict)
            else None
        )
        if item["cp_live_value"] != expected_live:
            errors.append("cp_live_value_mismatch")
        expected_observability = (
            self._clean(coordinate.get("observability"), 80)
            if isinstance(coordinate, dict)
            else None
        )
        if item["cp_observability"] != expected_observability:
            errors.append("cp_observability_mismatch")
        expected_confidence = (
            coordinate.get("confidence")
            if isinstance(coordinate, dict)
            else None
        )
        if item["cp_confidence"] != expected_confidence:
            errors.append("cp_confidence_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            snapshot_id=item["snapshot_id"],
            state_lane=item["state_lane"],
            cp_value=item["cp_value"],
            result_state=item["result_state"],
            status=item["status"],
            snapshot_manifest=snapshot,
        )
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            source_manifest_sha256=item["source_manifest_sha256"],
            metadata=item["metadata"],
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
            "coordinate_recalibrated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "CPChosenPersonStateEngine",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
]
