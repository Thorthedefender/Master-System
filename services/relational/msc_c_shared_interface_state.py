"""CAP-093 C shared-interface state projection.

Transaction 121 established the canonical C_TE ontology. Transaction 124 makes
an explicit native snapshot's exact C.value coordinate inspectable as C_TE state
without inventing thresholds, recalibrating C, or rewriting the source snapshot.
Historical snapshots may be projected only through an explicit evaluation
receipt; they are never silently reinterpreted in place.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from services.relational.msc_shared_interface_ontology import (
    ONTOLOGY_KEY,
    SharedInterfaceOntologyEngine,
)


SCHEMA = "MSC-C-SHARED-INTERFACE-STATE-1.0"
ERROR = "MSC-RC-C-SHARED-INTERFACE-STATE-001"
PRIMARY_AUTHORITY_LAW = "AUTH-036"
AUTHORITY_LAWS = (
    "AUTH-036",
    "AUTH-032",
    "AUTH-038",
    "AUTH-039",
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


class CSharedInterfaceStateEngine:
    """Project an exact native C coordinate under verified C_TE semantics."""

    def __init__(
        self,
        store: Any,
        ontology_engine: SharedInterfaceOntologyEngine | None = None,
    ) -> None:
        self.store = store
        self.ontology_engine = (
            ontology_engine or SharedInterfaceOntologyEngine(store)
        )
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS c_shared_interface_state_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    ontology_evaluation_id TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    state_lane TEXT NOT NULL,
                    c_value_json TEXT NOT NULL,
                    c_live_value REAL,
                    c_observability TEXT,
                    c_confidence REAL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(snapshot_id) REFERENCES snapshots(snapshot_id),
                    FOREIGN KEY(ontology_evaluation_id)
                        REFERENCES shared_interface_ontology_evaluations(
                            evaluation_id
                        )
                );
                CREATE INDEX IF NOT EXISTS idx_rel_c_shared_interface_state
                    ON c_shared_interface_state_evaluations(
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
            "source_capability": "CAP-093",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "R/S Wall; Sept13 ontology",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/CoreWall",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "ontology_key": ONTOLOGY_KEY,
            "verified_c_te_ontology_receipt_required": True,
            "explicit_snapshot_binding_required": True,
            "exact_c_coordinate_preserved": True,
            "numeric_c_thresholds_defined_here": False,
            "numeric_c_recalibration_performed_here": False,
            "c_state_is_relationship_title": False,
            "relationship_title_is_c_state": False,
            "legacy_rel_off_severs_c_interface": False,
            "downstream_service_contraction_severs_c_interface": False,
            "missing_c_coordinate_is_zero": False,
            "missing_c_coordinate_is_unknown": True,
            "derived_state_can_upgrade_source_authority": False,
            "evaluation_mutates_snapshot": False,
            "evaluation_mutates_c_coordinate": False,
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
            "transaction_125_f_state_implemented_here": False,
        }

    def _load_ontology(
        self,
        *,
        relation_id: str,
        ontology_evaluation_id: str,
    ) -> dict[str, Any]:
        verification = self.ontology_engine.verify_evaluation(
            ontology_evaluation_id
        )
        if not verification.get("ok"):
            raise ValueError(
                ERROR + ": C_TE ontology receipt failed readback verification"
            )
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM shared_interface_ontology_evaluations
                WHERE evaluation_id=? AND relation_id=? AND ontology_key=?
                """,
                (ontology_evaluation_id, relation_id, ONTOLOGY_KEY),
            ).fetchone()
        if row is None:
            raise ValueError(
                ERROR + ": ontology evaluation does not belong to relation"
            )
        item = dict(row)
        if item.get("status") != "ONTOLOGY_RESOLVED":
            raise ValueError(
                ERROR + ": C shared-interface state requires resolved C_TE ontology"
            )
        if item.get("result_state") != "C_TE_SHARED_INTERFACE_ONTOLOGY_RESOLVED":
            raise ValueError(
                ERROR + ": ontology evaluation is not canonical C_TE resolution"
            )
        return {
            "evaluation_id": item["evaluation_id"],
            "relation_id": item["relation_id"],
            "ontology_key": item["ontology_key"],
            "evidence_event_ids": self._decode(
                item["evidence_event_ids_json"],
                [],
            ),
            "evidence_count": int(item["evidence_count"]),
            "result_state": item["result_state"],
            "status": item["status"],
            "topology": self._decode(item["topology_json"], {}),
            "source_manifest_sha256": item["source_manifest_sha256"],
            "evaluation_fingerprint": item["evaluation_fingerprint"],
            "created_at": item["created_at"],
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

        c_coordinates = [
            coordinate
            for coordinate in snapshot.get("coordinates") or []
            if str(coordinate.get("node_key") or "").upper() == "C"
            and str(coordinate.get("coordinate_key") or "").lower() == "value"
        ]
        if len(c_coordinates) > 1:
            raise ValueError(ERROR + ": snapshot contains ambiguous C.value state")
        coordinate = c_coordinates[0] if c_coordinates else None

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
            "c_coordinate": coordinate,
            "migration_lineage": migration,
        }
        return snapshot_manifest, coordinate, lane

    @staticmethod
    def _result(
        coordinate: dict[str, Any] | None,
    ) -> tuple[str, str]:
        if coordinate is None:
            return "UNKNOWN_NO_C_COORDINATE", "UNKNOWN_NO_DATA"
        return "C_TE_EXACT_STATE_RESOLVED", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        ontology_evaluation_id: str,
        snapshot_id: str,
        state_lane: str,
        c_value: Any,
        result_state: str,
        status: str,
        ontology_manifest: dict[str, Any],
        snapshot_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "ontology_evaluation_id": ontology_evaluation_id,
                    "snapshot_id": snapshot_id,
                    "state_lane": state_lane,
                    "c_value": c_value,
                    "result_state": result_state,
                    "status": status,
                    "ontology_manifest": ontology_manifest,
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
        item["c_value"] = json.loads(item.pop("c_value_json"))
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
        ontology_evaluation_id: str,
        snapshot_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        ontology_evaluation_id = self._clean(
            ontology_evaluation_id,
            300,
        )
        snapshot_id = self._clean(snapshot_id, 300)
        if not all((relation_id, ontology_evaluation_id, snapshot_id)):
            raise ValueError(
                ERROR
                + ": relation_id, ontology_evaluation_id, and snapshot_id are required"
            )
        self.store.get_relation(relation_id)
        ontology = self._load_ontology(
            relation_id=relation_id,
            ontology_evaluation_id=ontology_evaluation_id,
        )
        snapshot, coordinate, lane = self._load_snapshot(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
        )
        result_state, status = self._result(coordinate)
        c_value = coordinate.get("value") if coordinate is not None else None
        c_live_value = (
            coordinate.get("live_value") if coordinate is not None else None
        )
        c_observability = (
            self._clean(coordinate.get("observability"), 80)
            if coordinate is not None
            else None
        )
        c_confidence = (
            coordinate.get("confidence") if coordinate is not None else None
        )
        source_manifest = {
            "ontology": ontology,
            "snapshot": snapshot,
            "projection": {
                "ontology_key": ONTOLOGY_KEY,
                "node_key": "C",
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
            ontology_evaluation_id=ontology_evaluation_id,
            snapshot_id=snapshot_id,
            state_lane=lane,
            c_value=c_value,
            result_state=result_state,
            status=status,
            ontology_manifest=ontology,
            snapshot_manifest=snapshot,
        )
        fingerprint = self._fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM c_shared_interface_state_evaluations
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

        evaluation_id = "rel-c-shared-state-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO c_shared_interface_state_evaluations(
                    evaluation_id,relation_id,ontology_evaluation_id,
                    snapshot_id,state_lane,c_value_json,c_live_value,
                    c_observability,c_confidence,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    ontology_evaluation_id,
                    snapshot_id,
                    lane,
                    _json(c_value),
                    c_live_value,
                    c_observability,
                    c_confidence,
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
                SELECT * FROM c_shared_interface_state_evaluations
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
                SELECT * FROM c_shared_interface_state_evaluations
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
                SELECT * FROM c_shared_interface_state_evaluations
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
        ontology = source.get("ontology")
        snapshot = source.get("snapshot")
        projection = source.get("projection")
        if not isinstance(ontology, dict):
            errors.append("ontology_manifest_not_object")
            ontology = {}
        if not isinstance(snapshot, dict):
            errors.append("snapshot_manifest_not_object")
            snapshot = {}
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object")
            projection = {}

        if ontology.get("evaluation_id") != item["ontology_evaluation_id"]:
            errors.append("ontology_evaluation_id_mismatch")
        if ontology.get("relation_id") != item["relation_id"]:
            errors.append("ontology_relation_mismatch")
        if ontology.get("ontology_key") != ONTOLOGY_KEY:
            errors.append("ontology_key_mismatch")
        if ontology.get("status") != "ONTOLOGY_RESOLVED":
            errors.append("ontology_not_resolved")
        if snapshot.get("snapshot_id") != item["snapshot_id"]:
            errors.append("snapshot_id_mismatch")
        if snapshot.get("relation_id") != item["relation_id"]:
            errors.append("snapshot_relation_mismatch")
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

        coordinate = snapshot.get("c_coordinate")
        if coordinate is not None and not isinstance(coordinate, dict):
            errors.append("c_coordinate_not_object")
            coordinate = None
        expected_result, expected_status = self._result(coordinate)
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        expected_value = (
            coordinate.get("value") if isinstance(coordinate, dict) else None
        )
        if item["c_value"] != expected_value:
            errors.append("c_value_mismatch")
        expected_live = (
            coordinate.get("live_value")
            if isinstance(coordinate, dict)
            else None
        )
        if item["c_live_value"] != expected_live:
            errors.append("c_live_value_mismatch")
        expected_observability = (
            self._clean(coordinate.get("observability"), 80)
            if isinstance(coordinate, dict)
            else None
        )
        if item["c_observability"] != expected_observability:
            errors.append("c_observability_mismatch")
        expected_confidence = (
            coordinate.get("confidence")
            if isinstance(coordinate, dict)
            else None
        )
        if item["c_confidence"] != expected_confidence:
            errors.append("c_confidence_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            ontology_evaluation_id=item["ontology_evaluation_id"],
            snapshot_id=item["snapshot_id"],
            state_lane=item["state_lane"],
            c_value=item["c_value"],
            result_state=item["result_state"],
            status=item["status"],
            ontology_manifest=ontology,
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
    "CSharedInterfaceStateEngine",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
]
