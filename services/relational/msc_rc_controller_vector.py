"""CAP-100 RC observable-controller vector projection.

Transaction 09 imports exact reviewed Learning Thor RC vectors into native
relational snapshots as cost, reciprocity, sustain, initiation, and escalation.
Transaction 131 exposes one explicitly selected snapshot's exact RC observable
output-controller vector without converting controller coordinates into action
sensor classifications, consent, enactment, selection, or relationship state.

Historical snapshots may be projected only through an explicit evaluation
receipt; they are never silently reinterpreted in place.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-RC-CONTROLLER-VECTOR-1.0"
ERROR = "MSC-RC-CONTROLLER-VECTOR-001"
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
COORDINATE_KEYS = (
    "cost",
    "reciprocity",
    "sustain",
    "initiation",
    "escalation",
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


class RCControllerVectorEngine:
    """Project an exact native RC observable-controller vector."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS rc_controller_vector_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    state_lane TEXT NOT NULL,
                    rc_vector_json TEXT NOT NULL,
                    rc_coordinates_json TEXT NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_rel_rc_controller_vector
                    ON rc_controller_vector_evaluations(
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
            "source_capability": "CAP-100",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "RC8 + live trackers",
            "source_semantic": "cost/reciprocity/sustain/initiation/escalation evidence",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/RCController",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "explicit_snapshot_binding_required": True,
            "coordinate_order": list(COORDINATE_KEYS),
            "exact_rc_controller_vector_preserved": True,
            "source_controller_values_consumed_as_frozen_state": True,
            "numeric_rc_thresholds_derived_here": False,
            "numeric_rc_recalibration_performed_here": False,
            "rc_mode_is_r_or_s_action_ladder": False,
            "rc_vector_is_r_or_s_wall_magnitude": False,
            "rc_vector_is_relationship_state": False,
            "rc_reciprocity_coordinate_is_action_sensor_reciprocity_class": False,
            "rc_initiation_coordinate_is_reinitiator_class": False,
            "rc_escalation_coordinate_is_escalator_class": False,
            "rc_vector_implies_global_escalation_event": False,
            "rc_vector_is_formal_selection": False,
            "rc_vector_is_partner_selection": False,
            "rc_vector_implies_relationship_title": False,
            "rc_vector_implies_enactment": False,
            "rc_vector_implies_consent": False,
            "rc_vector_implies_exclusivity": False,
            "rc_vector_implies_declared_partner_choice": False,
            "missing_rc_vector_is_zero_vector": False,
            "missing_rc_vector_is_unknown": True,
            "partial_rc_vector_is_resolved": False,
            "derived_state_can_upgrade_source_authority": False,
            "evaluation_mutates_snapshot": False,
            "evaluation_mutates_rc_coordinates": False,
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
            "transaction_132_dc_r6_diagnostic_implemented_here": False,
        }

    def _load_snapshot(
        self,
        *,
        relation_id: str,
        snapshot_id: str,
    ) -> tuple[dict[str, Any], dict[str, dict[str, Any]], str]:
        snapshot = self.store.get_snapshot(snapshot_id)
        if snapshot.get("relation_id") != relation_id:
            raise ValueError(ERROR + ": snapshot does not belong to relation")

        coordinates: dict[str, dict[str, Any]] = {}
        for coordinate in snapshot.get("coordinates") or []:
            if str(coordinate.get("node_key") or "").upper() != "RC":
                continue
            key = str(coordinate.get("coordinate_key") or "").lower()
            if key not in COORDINATE_KEYS:
                continue
            if key in coordinates:
                raise ValueError(
                    ERROR + ": snapshot contains ambiguous RC." + key + " state"
                )
            coordinates[key] = coordinate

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
            "rc_coordinates": {
                key: coordinates[key]
                for key in COORDINATE_KEYS
                if key in coordinates
            },
            "migration_lineage": migration,
        }
        return snapshot_manifest, coordinates, lane

    @staticmethod
    def _vector(
        coordinates: dict[str, dict[str, Any]],
    ) -> list[Any] | None:
        if any(key not in coordinates for key in COORDINATE_KEYS):
            return None
        return [coordinates[key].get("value") for key in COORDINATE_KEYS]

    @staticmethod
    def _result(
        coordinates: dict[str, dict[str, Any]],
    ) -> tuple[str, str]:
        count = sum(1 for key in COORDINATE_KEYS if key in coordinates)
        if count == 0:
            return "UNKNOWN_NO_RC_VECTOR", "UNKNOWN_NO_DATA"
        if count != len(COORDINATE_KEYS):
            return "UNKNOWN_INCOMPLETE_RC_CONTROLLER_VECTOR", "UNKNOWN_PARTIAL_DATA"
        return "RC_EXACT_CONTROLLER_VECTOR_RESOLVED", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        snapshot_id: str,
        state_lane: str,
        rc_vector: list[Any] | None,
        rc_coordinates: dict[str, dict[str, Any]],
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
                    "rc_vector": rc_vector,
                    "rc_coordinates": rc_coordinates,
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
        item["rc_vector"] = json.loads(item.pop("rc_vector_json"))
        raw_coordinates = json.loads(item.pop("rc_coordinates_json"))
        item["rc_coordinates"] = {
            key: raw_coordinates[key]
            for key in COORDINATE_KEYS
            if key in raw_coordinates
        }
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/RCController"
        item["snapshot_mutated"] = False
        item["controller_reclassified"] = False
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
        snapshot, coordinates, lane = self._load_snapshot(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
        )
        result_state, status = self._result(coordinates)
        rc_coordinates = {
            key: coordinates[key]
            for key in COORDINATE_KEYS
            if key in coordinates
        }
        rc_vector = self._vector(coordinates)
        source_manifest = {
            "snapshot": snapshot,
            "projection": {
                "semantic": "observable output controller vector",
                "node_key": "RC",
                "coordinate_keys": list(COORDINATE_KEYS),
                "state_lane": lane,
                "explicit_projection": True,
                "source_controller_state": True,
                "action_sensor_mapping_applied": False,
                "snapshot_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
            state_lane=lane,
            rc_vector=rc_vector,
            rc_coordinates=rc_coordinates,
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
                SELECT * FROM rc_controller_vector_evaluations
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

        evaluation_id = "rel-rc-controller-vector-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO rc_controller_vector_evaluations(
                    evaluation_id,relation_id,snapshot_id,state_lane,
                    rc_vector_json,rc_coordinates_json,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    snapshot_id,
                    lane,
                    _json(rc_vector),
                    _json(rc_coordinates),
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
                SELECT * FROM rc_controller_vector_evaluations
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
                SELECT * FROM rc_controller_vector_evaluations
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
                SELECT * FROM rc_controller_vector_evaluations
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
        if projection.get("semantic") != "observable output controller vector":
            errors.append("rc_controller_semantic_mismatch")
        if projection.get("node_key") != "RC":
            errors.append("node_key_mismatch")
        if projection.get("coordinate_keys") != list(COORDINATE_KEYS):
            errors.append("coordinate_order_mismatch")
        if projection.get("state_lane") != item["state_lane"]:
            errors.append("state_lane_mismatch")
        if projection.get("explicit_projection") is not True:
            errors.append("projection_not_explicit")
        if projection.get("source_controller_state") is not True:
            errors.append("source_controller_state_not_preserved")
        if projection.get("action_sensor_mapping_applied") is not False:
            errors.append("unexpected_action_sensor_mapping")
        if projection.get("snapshot_rewritten") is not False:
            errors.append("snapshot_rewrite_claim")

        raw_coordinates = snapshot.get("rc_coordinates")
        if not isinstance(raw_coordinates, dict):
            errors.append("rc_coordinates_not_object")
            raw_coordinates = {}
        expected_coordinates = {
            key: raw_coordinates[key]
            for key in COORDINATE_KEYS
            if key in raw_coordinates
        }
        expected_result, expected_status = self._result(
            expected_coordinates
        )
        expected_vector = self._vector(expected_coordinates)
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["rc_vector"] != expected_vector:
            errors.append("rc_vector_mismatch")
        if item["rc_coordinates"] != expected_coordinates:
            errors.append("rc_coordinates_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            snapshot_id=item["snapshot_id"],
            state_lane=item["state_lane"],
            rc_vector=item["rc_vector"],
            rc_coordinates=item["rc_coordinates"],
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
            "controller_reclassified": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "COORDINATE_KEYS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "RCControllerVectorEngine",
    "SCHEMA",
]
