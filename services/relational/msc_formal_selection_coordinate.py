"""CAP-106 FormalSelection coordinate projection.

Transaction 09 imports reviewed Learning Thor upper-band R6 vectors into
immutable native relational snapshots. Transaction 137 exposes the exact
FormalSelection coordinate across DC/REL/GI/CH without deriving it from
BehavioralSelection, relationship movement, title, enactment, or consent.

FormalSelection is evidence-hard. Nonzero native snapshot state is already
required by the relational store to use an evidence-hard source type and
known observability; this projection preserves that authority exactly.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-FORMAL-SELECTION-COORDINATE-1.0"
ERROR = "MSC-RC-FORMAL-SELECTION-001"
R6_ARCHITECTURE = "MSC-MUAC-0.3_R6"
PRIMARY_AUTHORITY_LAW = "AUTH-040"
AUTHORITY_LAWS = (
    "AUTH-024",
    "AUTH-027",
    "AUTH-032",
    "AUTH-034",
    "AUTH-035",
    "AUTH-036",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
)
UPPER_BAND_NODES = ("DC", "REL", "GI", "CH")
COORDINATE_KEY = "formal_selection"
EVIDENCE_HARD_SOURCE_TYPES = (
    "explicit",
    "evidence_hard",
    "formal_close",
    "migration_frozen",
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


class FormalSelectionCoordinateEngine:
    """Project one snapshot's exact R6 FormalSelection coordinate slice."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS formal_selection_coordinate_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    state_lane TEXT NOT NULL,
                    coordinate_values_json TEXT NOT NULL,
                    coordinate_records_json TEXT NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_formal_selection_coordinate
                    ON formal_selection_coordinate_evaluations(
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
            "source_capability": "CAP-106",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "BehavioralSelection cutover 2026-09-20",
            "source_packet": "formal/constitutive selection evidence",
            "source_semantic": "explicit selection evidence",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/UpperBandR6",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "explicit_snapshot_binding_required": True,
            "required_measurement_architecture": R6_ARCHITECTURE,
            "upper_band_node_order": list(UPPER_BAND_NODES),
            "coordinate_key": COORDINATE_KEY,
            "formal_selection_is_evidence_hard": True,
            "nonzero_formal_selection_requires_known_observability": True,
            "evidence_hard_source_types": list(EVIDENCE_HARD_SOURCE_TYPES),
            "behavioral_selection_distinct_from_formal_selection": True,
            "behavioral_selection_promotes_formal_selection": False,
            "legacy_selection_reinterpreted_as_formal_selection": False,
            "r_or_s_selection_reinterpreted_as_formal_selection": False,
            "willingness_reinterpreted_as_formal_selection": False,
            "action_rung_reinterpreted_as_formal_selection": False,
            "receive_reinterpreted_as_formal_selection": False,
            "reciprocity_reinterpreted_as_formal_selection": False,
            "relationship_movement_reinterpreted_as_formal_selection": False,
            "relationship_title_reinterpreted_as_formal_selection": False,
            "enactment_reinterpreted_as_formal_selection": False,
            "consent_reinterpreted_as_formal_selection": False,
            "coordinate_recomputed_from_action_sensor": False,
            "formal_selection_implies_relationship_title": False,
            "formal_selection_implies_exclusivity": False,
            "formal_selection_implies_declared_partner_choice": False,
            "formal_selection_implies_enactment": False,
            "formal_selection_implies_consent": False,
            "derived_state_can_upgrade_source_authority": False,
            "evaluation_mutates_snapshot": False,
            "evaluation_mutates_behavioral_selection": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "historical_snapshot_rewritten": False,
            "historical_projection_requires_explicit_receipt": True,
            "old_snapshot_silently_reinterpreted": False,
            "source_horizon_disclosure_preserved": True,
            "historical_live_lane_preserved": True,
            "transaction_138_known_observed_shadow_implemented_here": False,
        }

    def _load_snapshot(
        self,
        *,
        relation_id: str,
        snapshot_id: str,
    ) -> tuple[
        dict[str, Any],
        dict[str, dict[str, Any]],
        dict[str, dict[str, Any]],
        str,
        str,
    ]:
        snapshot = self.store.get_snapshot(snapshot_id)
        if snapshot.get("relation_id") != relation_id:
            raise ValueError(ERROR + ": snapshot does not belong to relation")

        formal: dict[str, dict[str, Any]] = {}
        behavioral: dict[str, dict[str, Any]] = {}
        legacy_selection: dict[str, dict[str, Any]] = {}
        for coordinate in snapshot.get("coordinates") or []:
            node = str(coordinate.get("node_key") or "").upper()
            if node not in UPPER_BAND_NODES:
                continue
            key = str(coordinate.get("coordinate_key") or "").lower()
            if key == COORDINATE_KEY:
                if node in formal:
                    raise ValueError(
                        ERROR + ": snapshot contains ambiguous " + node
                        + ".formal_selection state"
                    )
                formal[node] = coordinate
            elif key == "behavioral_selection":
                behavioral[node] = coordinate
            elif key == "selection":
                legacy_selection[node] = coordinate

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
            "formal_selection_source_records": {
                node: formal[node]
                for node in UPPER_BAND_NODES
                if node in formal
            },
            "behavioral_selection_source_records": {
                node: behavioral[node]
                for node in UPPER_BAND_NODES
                if node in behavioral
            },
            "legacy_upper_selection_source_records": {
                node: legacy_selection[node]
                for node in UPPER_BAND_NODES
                if node in legacy_selection
            },
            "migration_lineage": migration,
        }
        return snapshot_manifest, formal, behavioral, lane, architecture

    @staticmethod
    def _values(
        coordinates: dict[str, dict[str, Any]],
    ) -> list[Any] | None:
        if any(node not in coordinates for node in UPPER_BAND_NODES):
            return None
        return [
            coordinates[node].get("value")
            for node in UPPER_BAND_NODES
        ]

    @staticmethod
    def _authority_valid(
        coordinates: dict[str, dict[str, Any]],
    ) -> bool:
        allowed = set(EVIDENCE_HARD_SOURCE_TYPES)
        for coordinate in coordinates.values():
            value = coordinate.get("value")
            live = coordinate.get("live_value")
            nonzero = any(
                isinstance(candidate, (int, float))
                and float(candidate) != 0.0
                for candidate in (value, live)
            )
            if not nonzero:
                continue
            if str(coordinate.get("source_type") or "").lower() not in allowed:
                return False
            if str(coordinate.get("observability") or "").lower() != "known":
                return False
        return True

    @classmethod
    def _result(
        cls,
        *,
        architecture: str,
        coordinates: dict[str, dict[str, Any]],
    ) -> tuple[str, str]:
        if architecture != R6_ARCHITECTURE:
            return "UNKNOWN_NON_R6_ARCHITECTURE", "UNKNOWN_ARCHITECTURE"
        count = sum(1 for node in UPPER_BAND_NODES if node in coordinates)
        if count == 0:
            return "UNKNOWN_NO_FORMAL_SELECTION_COORDINATE", "UNKNOWN_NO_DATA"
        if count != len(UPPER_BAND_NODES):
            return (
                "UNKNOWN_INCOMPLETE_FORMAL_SELECTION_COORDINATE",
                "UNKNOWN_PARTIAL_DATA",
            )
        if not cls._authority_valid(coordinates):
            return (
                "UNKNOWN_INVALID_FORMAL_SELECTION_AUTHORITY",
                "UNKNOWN_AUTHORITY",
            )
        return "FORMAL_SELECTION_COORDINATE_RESOLVED", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        snapshot_id: str,
        state_lane: str,
        coordinate_values: list[Any] | None,
        coordinate_records: dict[str, dict[str, Any]],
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
                    "coordinate_values": coordinate_values,
                    "coordinate_records": coordinate_records,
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
        item["coordinate_values"] = json.loads(
            item.pop("coordinate_values_json")
        )
        raw_records = json.loads(item.pop("coordinate_records_json"))
        item["coordinate_records"] = {
            node: raw_records[node]
            for node in UPPER_BAND_NODES
            if node in raw_records
        }
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        snapshot = item["source_manifest"].get("snapshot") or {}
        for field in (
            "behavioral_selection_source_records",
            "formal_selection_source_records",
            "legacy_upper_selection_source_records",
        ):
            raw = snapshot.get(field)
            if isinstance(raw, dict):
                snapshot[field] = {
                    node: raw[node]
                    for node in UPPER_BAND_NODES
                    if node in raw
                }
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/UpperBandR6"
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
        snapshot, formal, behavioral, lane, architecture = self._load_snapshot(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
        )
        result_state, status = self._result(
            architecture=architecture,
            coordinates=formal,
        )
        coordinate_records = {
            node: formal[node]
            for node in UPPER_BAND_NODES
            if node in formal
        }
        coordinate_values = (
            self._values(formal)
            if architecture == R6_ARCHITECTURE
            and len(formal) == len(UPPER_BAND_NODES)
            else None
        )
        source_manifest = {
            "snapshot": snapshot,
            "projection": {
                "semantic": "durable FormalSelection coordinate",
                "required_measurement_architecture": R6_ARCHITECTURE,
                "observed_measurement_architecture": architecture,
                "coordinate_key": COORDINATE_KEY,
                "upper_band_node_order": list(UPPER_BAND_NODES),
                "state_lane": lane,
                "explicit_projection": True,
                "formal_constitutive_selection_evidence_preserved": True,
                "evidence_hard_authority_validated": self._authority_valid(formal),
                "behavioral_selection_promotion_applied": False,
                "action_sensor_recomputation_applied": False,
                "legacy_selection_mapping_applied": False,
                "behavioral_selection_records_observed": {
                    node: behavioral[node]
                    for node in UPPER_BAND_NODES
                    if node in behavioral
                },
                "snapshot_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
            state_lane=lane,
            coordinate_values=coordinate_values,
            coordinate_records=coordinate_records,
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
                SELECT * FROM formal_selection_coordinate_evaluations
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

        evaluation_id = "rel-formal-selection-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO formal_selection_coordinate_evaluations(
                    evaluation_id,relation_id,snapshot_id,state_lane,
                    coordinate_values_json,coordinate_records_json,
                    result_state,status,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    snapshot_id,
                    lane,
                    _json(coordinate_values),
                    _json(coordinate_records),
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
                SELECT * FROM formal_selection_coordinate_evaluations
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
                SELECT * FROM formal_selection_coordinate_evaluations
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
                SELECT * FROM formal_selection_coordinate_evaluations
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
        if projection.get("semantic") != "durable FormalSelection coordinate":
            errors.append("formal_selection_semantic_mismatch")
        if projection.get("required_measurement_architecture") != R6_ARCHITECTURE:
            errors.append("required_architecture_mismatch")
        observed_architecture = str(
            snapshot.get("measurement_architecture") or ""
        )
        if projection.get("observed_measurement_architecture") != observed_architecture:
            errors.append("observed_architecture_mismatch")
        if projection.get("coordinate_key") != COORDINATE_KEY:
            errors.append("coordinate_key_mismatch")
        if projection.get("upper_band_node_order") != list(UPPER_BAND_NODES):
            errors.append("upper_band_node_order_mismatch")
        if projection.get("state_lane") != item["state_lane"]:
            errors.append("state_lane_mismatch")
        if projection.get("explicit_projection") is not True:
            errors.append("projection_not_explicit")
        if projection.get("behavioral_selection_promotion_applied") is not False:
            errors.append("behavioral_selection_promotion_claim")
        if projection.get("action_sensor_recomputation_applied") is not False:
            errors.append("action_sensor_recomputation_claim")
        if projection.get("legacy_selection_mapping_applied") is not False:
            errors.append("legacy_selection_mapping_claim")
        if projection.get("snapshot_rewritten") is not False:
            errors.append("snapshot_rewrite_claim")

        raw_records = snapshot.get("formal_selection_source_records")
        if not isinstance(raw_records, dict):
            errors.append("formal_selection_records_not_object")
            raw_records = {}
        expected_records = {
            node: raw_records[node]
            for node in UPPER_BAND_NODES
            if node in raw_records
        }
        expected_result, expected_status = self._result(
            architecture=observed_architecture,
            coordinates=expected_records,
        )
        expected_values = (
            self._values(expected_records)
            if observed_architecture == R6_ARCHITECTURE
            and len(expected_records) == len(UPPER_BAND_NODES)
            else None
        )
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["coordinate_values"] != expected_values:
            errors.append("coordinate_values_mismatch")
        if item["coordinate_records"] != expected_records:
            errors.append("coordinate_records_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        if projection.get("evidence_hard_authority_validated") is not (
            self._authority_valid(expected_records)
        ):
            errors.append("evidence_hard_authority_validation_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            snapshot_id=item["snapshot_id"],
            state_lane=item["state_lane"],
            coordinate_values=item["coordinate_values"],
            coordinate_records=item["coordinate_records"],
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
    "COORDINATE_KEY",
    "ERROR",
    "EVIDENCE_HARD_SOURCE_TYPES",
    "PRIMARY_AUTHORITY_LAW",
    "R6_ARCHITECTURE",
    "UPPER_BAND_NODES",
    "FormalSelectionCoordinateEngine",
    "SCHEMA",
]
