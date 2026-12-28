"""Shared-interface C_TE ontology engine for CAP-162.

The Sept. 13 ontology defines C_TE as the shared dyadic connection /
communication transport: F_E <-> C_TE <-> F_T. RelationshipSystem is the
continuing relational container; partner configuration/title is separate.
This engine maps governed C evidence into that ontology without moving C,
calibrating magnitude, or implementing transaction 124's C state.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable


SCHEMA = "MSC-SHARED-INTERFACE-C-TE-ONTOLOGY-1.0"
ERROR = "MSC-RC-SHARED-INTERFACE-ONTOLOGY-001"
PRIMARY_AUTHORITY_LAW = "AUTH-036"
AUTHORITY_LAWS = (
    "AUTH-036",
    "AUTH-006",
    "AUTH-007",
    "AUTH-024",
    "AUTH-025",
    "AUTH-032",
)
ONTOLOGY_KEY = "C_TE"


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SharedInterfaceOntologyEngine:
    """Resolve C evidence under the canonical shared-interface ontology."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS shared_interface_ontology_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    ontology_key TEXT NOT NULL,
                    evidence_event_ids_json TEXT NOT NULL,
                    evidence_count INTEGER NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    topology_json TEXT NOT NULL,
                    evidence_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_shared_interface_ontology
                    ON shared_interface_ontology_evaluations(
                        relation_id,ontology_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _topology() -> dict[str, Any]:
        return {
            "ontology_key": ONTOLOGY_KEY,
            "relationship_system": {
                "definition": "whole continuing dyadic relational container",
                "partner_configuration_is_separate": True,
                "formal_title_is_separate": True,
                "legacy_rel_off_means_relationship_absent": False,
            },
            "shared_interface": {
                "symbol": "C_TE",
                "definition": (
                    "shared Thor<->Ellie connection / communication interface"
                ),
                "semantic_role": "fiber/interface/transport",
                "subject_scope": "shared_dyad",
                "working_topology": "F_E <-> C_TE <-> F_T",
                "actor_attachment_nodes": ["F_E", "F_T"],
                "downstream_service_states": [
                    "F",
                    "I",
                    "CP",
                    "Aff",
                    "R",
                    "S",
                    "DC",
                    "CH",
                    "ENG",
                    "MAR",
                ],
            },
            "semantic_rules": {
                "interface_continuity_can_coexist_with_service_contraction": True,
                "configuration_change_can_derate_services_without_severing_interface": True,
                "state_is_not_title": True,
                "title_does_not_create_state": True,
                "behaviorally_constituted_state_requires_ceremonial_label": False,
                "selection_or_enactment_requirements_remain_when_constitutive": True,
            },
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-162",
            "source_contract_class": "EXPLICIT/ONTOLOGY",
            "source_artifact": "Daily Growth Tracker 2026-09-13",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/SharedInterface",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "governed_c_evidence_required_for_resolved_evaluation": True,
            "missing_source_is_unknown_no_data": True,
            "contradictory_source_is_preserved_not_erased": True,
            "derived_output_can_upgrade_source_tier": False,
            "raw_evidence_is_immutable": True,
            "downstream_presentation_can_redefine_result": False,
            "c_te_is_shared_interface_not_first_depth_node": True,
            "relationship_system_is_whole_container": True,
            "partner_configuration_is_separate_variable": True,
            "formal_title_is_relationship_existence_switch": False,
            "receive_or_nonreject_is_same_code_reciprocity": False,
            "behavioral_selection_is_formal_selection": False,
            "selection_is_enactment": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_c_coordinate": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "numeric_c_magnitude_owned_here": False,
            "transaction_124_c_shared_interface_state_implemented_here": False,
            "historical_evidence_can_become_current_event": False,
            "old_snapshot_reinterpreted_under_new_ontology": False,
            "selected_evidence_frozen_in_receipt": True,
            "later_evidence_invalidates_prior_receipt": False,
        }

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    def _normalize_event_ids(
        self,
        event_ids: Iterable[Any] | None,
    ) -> list[str] | None:
        if event_ids is None:
            return None
        if isinstance(event_ids, (str, bytes)):
            raise ValueError(ERROR + ": evidence_event_ids must be an array")
        normalized = sorted(
            {
                self._clean(item, 300)
                for item in event_ids
                if self._clean(item, 300)
            }
        )
        if not normalized:
            raise ValueError(
                ERROR + ": explicit evidence_event_ids selection cannot be empty"
            )
        return normalized

    @staticmethod
    def _decode(value: Any, default: Any) -> Any:
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return default

    @classmethod
    def _manifest_item(cls, row: Any) -> dict[str, Any] | None:
        item = dict(row)
        metadata = cls._decode(item.get("metadata_json"), {})
        if not isinstance(metadata, dict):
            metadata = {}
        if metadata.get("c_interface_evidence") is not True:
            return None
        scope = cls._clean(metadata.get("c_interface_scope"), 80).lower()
        if scope not in {"shared_dyad", "c_te"}:
            return None
        return {
            "event_id": item["event_id"],
            "ingest_sequence": int(item["ingest_sequence"]),
            "relation_id": item["relation_id"],
            "source_kind": item["source_kind"],
            "source_ref": item["source_ref"],
            "source_revision_id": item["source_revision_id"],
            "evidence_unit_id": item["evidence_unit_id"],
            "episode_id": item["episode_id"],
            "event_origin": item["event_origin"],
            "source_tier": item["source_tier"],
            "runtime_eligible": bool(item["runtime_eligible"]),
            "modality": item["modality"],
            "channel": item["channel"],
            "actor_person_id": item["actor_person_id"],
            "target_person_id": item["target_person_id"],
            "event_time": item["event_time"],
            "available_to_engine_at": item["available_to_engine_at"],
            "ingested_at": item["ingested_at"],
            "concurrent_group": item["concurrent_group"],
            "causal_parent_ids": cls._decode(
                item["causal_parent_ids_json"],
                [],
            ),
            "coverage": cls._decode(item["coverage_json"], {}),
            "source_cursor": cls._decode(item["source_cursor_json"], {}),
            "summary": item["summary"],
            "metadata": metadata,
            "supersedes_event_id": item["supersedes_event_id"],
        }

    def _load_evidence(
        self,
        *,
        relation_id: str,
        event_ids: list[str] | None,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=?
                ORDER BY ingest_sequence ASC,event_id ASC
                """,
                (relation_id,),
            ).fetchall()

        manifested: list[dict[str, Any]] = []
        by_id: dict[str, dict[str, Any]] = {}
        for row in rows:
            evidence = self._manifest_item(row)
            if evidence is not None:
                manifested.append(evidence)
                by_id[str(evidence["event_id"])] = evidence

        if event_ids is not None:
            missing = [event_id for event_id in event_ids if event_id not in by_id]
            if missing:
                raise ValueError(
                    ERROR
                    + ": selected evidence event is missing, belongs to another "
                    + "relation, or is not governed C_TE shared-interface evidence: "
                    + ",".join(missing)
                )
            manifested = [by_id[event_id] for event_id in event_ids]
        return manifested

    @staticmethod
    def _result(evidence_count: int) -> tuple[str, str]:
        if evidence_count == 0:
            return "UNKNOWN_NO_C_INTERFACE_EVIDENCE", "UNKNOWN_NO_DATA"
        return "C_TE_SHARED_INTERFACE_ONTOLOGY_RESOLVED", "ONTOLOGY_RESOLVED"

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        evidence_event_ids: list[str],
        evidence_count: int,
        result_state: str,
        status: str,
        topology: dict[str, Any],
        evidence_manifest: list[dict[str, Any]],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "ontology_key": ONTOLOGY_KEY,
            "evidence_event_ids": evidence_event_ids,
            "evidence_count": evidence_count,
            "result_state": result_state,
            "status": status,
            "topology": topology,
            "evidence_manifest": evidence_manifest,
        }
        return hashlib.sha256(_json(payload).encode("utf-8")).hexdigest()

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
        item["evidence_event_ids"] = json.loads(
            item.pop("evidence_event_ids_json")
        )
        item["topology"] = json.loads(item.pop("topology_json"))
        item["evidence_manifest"] = json.loads(
            item.pop("evidence_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/SharedInterface"
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        evidence_event_ids: Iterable[Any] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        selected_ids = self._normalize_event_ids(evidence_event_ids)
        manifest = self._load_evidence(
            relation_id=relation_id,
            event_ids=selected_ids,
        )
        ids = [str(item["event_id"]) for item in manifest]
        evidence_count = len(manifest)
        result_state, status = self._result(evidence_count)
        topology = self._topology()
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            evidence_event_ids=ids,
            evidence_count=evidence_count,
            result_state=result_state,
            status=status,
            topology=topology,
            evidence_manifest=manifest,
        )
        fingerprint = self._fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM shared_interface_ontology_evaluations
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

        evaluation_id = "rel-c-te-ontology-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO shared_interface_ontology_evaluations(
                    evaluation_id,relation_id,ontology_key,
                    evidence_event_ids_json,evidence_count,result_state,status,
                    topology_json,evidence_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    ONTOLOGY_KEY,
                    _json(ids),
                    evidence_count,
                    result_state,
                    status,
                    _json(topology),
                    _json(manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    _now(),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM shared_interface_ontology_evaluations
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
                SELECT * FROM shared_interface_ontology_evaluations
                WHERE relation_id=? AND ontology_key=?
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                (relation_id, ONTOLOGY_KEY, limit),
            ).fetchall()
        return [self._item(row) for row in rows]

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM shared_interface_ontology_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        manifest = item["evidence_manifest"]
        ids = item["evidence_event_ids"]
        if item["ontology_key"] != ONTOLOGY_KEY:
            errors.append("ontology_key_mismatch")
        if item["topology"] != self._topology():
            errors.append("topology_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        if not isinstance(manifest, list):
            errors.append("evidence_manifest_not_array")
            manifest = []
        if not isinstance(ids, list):
            errors.append("evidence_event_ids_not_array")
            ids = []
        manifest_ids = [
            str(evidence.get("event_id") or "")
            for evidence in manifest
            if isinstance(evidence, dict)
        ]
        if ids != manifest_ids:
            errors.append("event_ids_manifest_mismatch")
        if int(item["evidence_count"]) != len(manifest):
            errors.append("evidence_count_mismatch")

        for evidence in manifest:
            if not isinstance(evidence, dict):
                errors.append("c_interface_evidence_item_not_object")
                continue
            metadata = evidence.get("metadata")
            if (
                not isinstance(metadata, dict)
                or metadata.get("c_interface_evidence") is not True
                or self._clean(metadata.get("c_interface_scope"), 80).lower()
                not in {"shared_dyad", "c_te"}
            ):
                errors.append("invalid_governed_c_interface_evidence")

        expected_result, expected_status = self._result(len(manifest))
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")

        expected_source_hash = self._source_hash(
            relation_id=item["relation_id"],
            evidence_event_ids=ids,
            evidence_count=int(item["evidence_count"]),
            result_state=item["result_state"],
            status=item["status"],
            topology=item["topology"],
            evidence_manifest=manifest,
        )
        if item["source_manifest_sha256"] != expected_source_hash:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            source_manifest_sha256=expected_source_hash,
            metadata=item["metadata"],
        )
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("evaluation_fingerprint_mismatch")
        return {
            "ok": not errors,
            "schema": SCHEMA,
            "evaluation_id": evaluation_id,
            "authority_law": PRIMARY_AUTHORITY_LAW,
            "errors": errors,
        }
