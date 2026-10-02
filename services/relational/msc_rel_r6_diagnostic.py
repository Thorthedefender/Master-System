"""CAP-102 REL R6 diagnostic projection.

Transaction 09 imports reviewed Learning Thor upper-band vectors into native
relational snapshots. Under MSC-MUAC-0.3_R6, REL has six coordinates:
traffic, availability, openness, willingness, behavioral_selection, and
formal_selection. Transaction 133 exposes that exact R6 diagnostic without
silently reinterpreting legacy five-coordinate REL state.

FormalSelection remains evidence-hard and distinct from BehavioralSelection,
enactment, consent, relationship title, and presentation.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-REL-R6-DIAGNOSTIC-1.0"
ERROR = "MSC-RC-REL-R6-DIAGNOSTIC-001"
R6_ARCHITECTURE = "MSC-MUAC-0.3_R6"
PRIMARY_AUTHORITY_LAW = "AUTH-040"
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
    "traffic",
    "availability",
    "openness",
    "willingness",
    "behavioral_selection",
    "formal_selection",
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


class RELR6DiagnosticEngine:
    """Project one named snapshot's exact REL R6 diagnostic state."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS rel_r6_diagnostic_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    state_lane TEXT NOT NULL,
                    rel_vector_json TEXT NOT NULL,
                    rel_coordinates_json TEXT NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_rel_rel_r6_diagnostic
                    ON rel_r6_diagnostic_evaluations(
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
            "source_capability": "CAP-102",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "LT-MUAC-0.3_R6",
            "source_semantic": "upper-band evidence",
            "source_packet": "relationship-process evidence",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/UpperBand",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "explicit_snapshot_binding_required": True,
            "required_measurement_architecture": R6_ARCHITECTURE,
            "coordinate_order": list(COORDINATE_KEYS),
            "exact_rel_r6_diagnostic_preserved": True,
            "behavioral_selection_distinct_from_formal_selection": True,
            "formal_selection_is_evidence_hard": True,
            "legacy_selection_reinterpreted_as_behavioral_selection": False,
            "legacy_selection_reinterpreted_as_formal_selection": False,
            "non_r6_snapshot_fails_closed": True,
            "missing_rel_r6_vector_is_zero_vector": False,
            "missing_rel_r6_vector_is_unknown": True,
            "partial_rel_r6_vector_is_resolved": False,
            "diagnostic_derives_formal_selection": False,
            "diagnostic_derives_behavioral_selection": False,
            "rel_r6_implies_partner_selection": False,
            "rel_r6_implies_relationship_title": False,
            "rel_r6_implies_enactment": False,
            "rel_r6_implies_consent": False,
            "rel_r6_implies_exclusivity": False,
            "rel_r6_implies_declared_partner_choice": False,
            "derived_state_can_upgrade_source_authority": False,
            "evaluation_mutates_snapshot": False,
            "evaluation_mutates_rel_coordinates": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_behavioral_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "historical_snapshot_rewritten": False,
            "historical_projection_requires_explicit_receipt": True,
            "old_snapshot_silently_reinterpreted": False,
            "source_horizon_disclosure_preserved": True,
            "historical_live_lane_preserved": True,
            "transaction_134_gi_r6_diagnostic_implemented_here": False,
            "transaction_135_ch_r6_diagnostic_implemented_here": False,
            "transaction_136_behavioral_selection_coordinate_implemented_here": False,
            "transaction_137_formal_selection_coordinate_implemented_here": False,
        }

    def _load_snapshot(
        self,
        *,
        relation_id: str,
        snapshot_id: str,
    ) -> tuple[
        dict[str, Any],
        dict[str, dict[str, Any]],
        str,
        str,
    ]:
        snapshot = self.store.get_snapshot(snapshot_id)
        if snapshot.get("relation_id") != relation_id:
            raise ValueError(ERROR + ": snapshot does not belong to relation")

        source_coordinates: dict[str, dict[str, Any]] = {}
        r6_coordinates: dict[str, dict[str, Any]] = {}
        for coordinate in snapshot.get("coordinates") or []:
            if str(coordinate.get("node_key") or "").upper() != "REL":
                continue
            key = str(coordinate.get("coordinate_key") or "").lower()
            if key in source_coordinates:
                raise ValueError(
                    ERROR + ": snapshot contains ambiguous REL." + key + " state"
                )
            source_coordinates[key] = coordinate
            if key in COORDINATE_KEYS:
                r6_coordinates[key] = coordinate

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

        architecture = self._clean(
            snapshot.get("measurement_architecture"),
            200,
        )
        snapshot_manifest = {
            "snapshot_id": snapshot["snapshot_id"],
            "relation_id": snapshot["relation_id"],
            "snapshot_kind": snapshot["snapshot_kind"],
            "as_of_time": snapshot["as_of_time"],
            "model_epoch": snapshot["model_epoch"],
            "architecture_version": snapshot["architecture_version"],
            "measurement_architecture": architecture,
            "parent_snapshot_id": snapshot["parent_snapshot_id"],
            "event_id": snapshot["event_id"],
            "immutable": bool(snapshot["immutable"]),
            "note": snapshot["note"],
            "created_at": snapshot["created_at"],
            "rel_source_coordinates": source_coordinates,
            "rel_r6_coordinates": {
                key: r6_coordinates[key]
                for key in COORDINATE_KEYS
                if key in r6_coordinates
            },
            "migration_lineage": migration,
        }
        return snapshot_manifest, r6_coordinates, lane, architecture

    @staticmethod
    def _vector(
        coordinates: dict[str, dict[str, Any]],
    ) -> list[Any] | None:
        if any(key not in coordinates for key in COORDINATE_KEYS):
            return None
        return [coordinates[key].get("value") for key in COORDINATE_KEYS]

    @staticmethod
    def _result(
        *,
        architecture: str,
        coordinates: dict[str, dict[str, Any]],
    ) -> tuple[str, str]:
        if architecture != R6_ARCHITECTURE:
            return "UNKNOWN_NON_R6_ARCHITECTURE", "UNKNOWN_ARCHITECTURE"
        count = sum(1 for key in COORDINATE_KEYS if key in coordinates)
        if count == 0:
            return "UNKNOWN_NO_REL_R6_VECTOR", "UNKNOWN_NO_DATA"
        if count != len(COORDINATE_KEYS):
            return "UNKNOWN_INCOMPLETE_REL_R6_VECTOR", "UNKNOWN_PARTIAL_DATA"
        return "REL_R6_EXACT_DIAGNOSTIC_RESOLVED", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        snapshot_id: str,
        state_lane: str,
        rel_vector: list[Any] | None,
        rel_coordinates: dict[str, dict[str, Any]],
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
                    "rel_vector": rel_vector,
                    "rel_coordinates": rel_coordinates,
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
        item["rel_vector"] = json.loads(item.pop("rel_vector_json"))
        raw_coordinates = json.loads(item.pop("rel_coordinates_json"))
        item["rel_coordinates"] = {
            key: raw_coordinates[key]
            for key in COORDINATE_KEYS
            if key in raw_coordinates
        }
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/UpperBand"
        item["snapshot_mutated"] = False
        item["snapshot_reinterpreted"] = False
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
        snapshot, coordinates, lane, architecture = self._load_snapshot(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
        )
        result_state, status = self._result(
            architecture=architecture,
            coordinates=coordinates,
        )
        rel_coordinates = {
            key: coordinates[key]
            for key in COORDINATE_KEYS
            if key in coordinates
        }
        rel_vector = (
            self._vector(coordinates)
            if architecture == R6_ARCHITECTURE
            else None
        )
        source_manifest = {
            "snapshot": snapshot,
            "projection": {
                "semantic": "durable relationship process R6 diagnostic",
                "node_key": "REL",
                "required_measurement_architecture": R6_ARCHITECTURE,
                "observed_measurement_architecture": architecture,
                "coordinate_keys": list(COORDINATE_KEYS),
                "state_lane": lane,
                "explicit_projection": True,
                "legacy_selection_mapping_applied": False,
                "behavioral_to_formal_selection_promotion_applied": False,
                "formal_selection_inference_applied": False,
                "snapshot_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
            state_lane=lane,
            rel_vector=rel_vector,
            rel_coordinates=rel_coordinates,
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
                SELECT * FROM rel_r6_diagnostic_evaluations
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

        evaluation_id = "rel-dc-r6-diagnostic-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO rel_r6_diagnostic_evaluations(
                    evaluation_id,relation_id,snapshot_id,state_lane,
                    rel_vector_json,rel_coordinates_json,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    snapshot_id,
                    lane,
                    _json(rel_vector),
                    _json(rel_coordinates),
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
                SELECT * FROM rel_r6_diagnostic_evaluations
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
                SELECT * FROM rel_r6_diagnostic_evaluations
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
                SELECT * FROM rel_r6_diagnostic_evaluations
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
        if projection.get("semantic") != "durable relationship process R6 diagnostic":
            errors.append("rel_r6_semantic_mismatch")
        if projection.get("node_key") != "REL":
            errors.append("node_key_mismatch")
        if projection.get("required_measurement_architecture") != R6_ARCHITECTURE:
            errors.append("required_architecture_mismatch")
        observed_architecture = str(
            snapshot.get("measurement_architecture") or ""
        )
        if projection.get("observed_measurement_architecture") != observed_architecture:
            errors.append("observed_architecture_mismatch")
        if projection.get("coordinate_keys") != list(COORDINATE_KEYS):
            errors.append("coordinate_order_mismatch")
        if projection.get("state_lane") != item["state_lane"]:
            errors.append("state_lane_mismatch")
        if projection.get("explicit_projection") is not True:
            errors.append("projection_not_explicit")
        if projection.get("legacy_selection_mapping_applied") is not False:
            errors.append("legacy_selection_mapping_claim")
        if (
            projection.get("behavioral_to_formal_selection_promotion_applied")
            is not False
        ):
            errors.append("behavioral_to_formal_selection_promotion_claim")
        if projection.get("formal_selection_inference_applied") is not False:
            errors.append("formal_selection_inference_claim")
        if projection.get("snapshot_rewritten") is not False:
            errors.append("snapshot_rewrite_claim")

        raw_coordinates = snapshot.get("rel_r6_coordinates")
        if not isinstance(raw_coordinates, dict):
            errors.append("rel_r6_coordinates_not_object")
            raw_coordinates = {}
        expected_coordinates = {
            key: raw_coordinates[key]
            for key in COORDINATE_KEYS
            if key in raw_coordinates
        }
        expected_result, expected_status = self._result(
            architecture=observed_architecture,
            coordinates=expected_coordinates,
        )
        expected_vector = (
            self._vector(expected_coordinates)
            if observed_architecture == R6_ARCHITECTURE
            else None
        )
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["rel_vector"] != expected_vector:
            errors.append("rel_vector_mismatch")
        if item["rel_coordinates"] != expected_coordinates:
            errors.append("rel_coordinates_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            snapshot_id=item["snapshot_id"],
            state_lane=item["state_lane"],
            rel_vector=item["rel_vector"],
            rel_coordinates=item["rel_coordinates"],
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
            "snapshot_reinterpreted": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "COORDINATE_KEYS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "R6_ARCHITECTURE",
    "RELR6DiagnosticEngine",
    "SCHEMA",
]
