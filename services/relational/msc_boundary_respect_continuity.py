"""CAP-257 boundary-respect continuity interaction engine.

Historical manual reinforcement establishes a narrow rule: respecting a
boundary can preserve relational continuity without forcing processing and
without implying deeper selection. The receipt is read-only over both the
Boundary/Consent gate and Relationship State.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-BOUNDARY-RESPECT-CONTINUITY-1.0"
ERROR = "MSC-RC-BOUNDARY-RESPECT-CONTINUITY-001"
PRIMARY_AUTHORITY_LAW = "AUTH-009"
AUTHORITY_LAWS = (
    "AUTH-009",
    "AUTH-024",
    "AUTH-027",
    "AUTH-035",
    "AUTH-036",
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


class BoundaryRespectContinuityEngine:
    """Persist bounded continuity credit after explicit boundary respect."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS boundary_respect_continuity_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_event_id TEXT NOT NULL,
                    gate_id TEXT NOT NULL,
                    boundary_key TEXT NOT NULL,
                    limit_respected INTEGER,
                    processing_forced INTEGER,
                    connection_continued INTEGER,
                    continuity_supported INTEGER NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    gate_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(source_event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(gate_id) REFERENCES gates(gate_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_boundary_respect_continuity
                    ON boundary_respect_continuity_evaluations(
                        relation_id,gate_id,created_at DESC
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

    @classmethod
    def _optional_bool(cls, metadata: dict[str, Any], key: str) -> bool | None:
        value = metadata.get(key)
        if value is None:
            return None
        if not isinstance(value, bool):
            raise ValueError(ERROR + f": {key} must be boolean or omitted")
        return value

    @classmethod
    def _source_manifest(cls, row: Any) -> dict[str, Any]:
        item = dict(row)
        metadata = cls._decode(item.get("metadata_json"), {})
        if not isinstance(metadata, dict):
            raise ValueError(ERROR + ": source metadata must be an object")
        if metadata.get("boundary_respect_observation") is not True:
            raise ValueError(
                ERROR + ": source event is not governed boundary-respect evidence"
            )
        boundary_key = cls._clean(metadata.get("boundary_key"), 300)
        if not boundary_key:
            raise ValueError(ERROR + ": boundary-respect event lacks boundary_key")
        source_basis = cls._clean(metadata.get("source_basis"), 4000)
        if not source_basis:
            raise ValueError(ERROR + ": boundary-respect event lacks source_basis")

        limit_respected = cls._optional_bool(metadata, "limit_respected")
        processing_forced = cls._optional_bool(metadata, "processing_forced")
        connection_continued = cls._optional_bool(
            metadata, "connection_continued"
        )
        return {
            "event_id": item["event_id"],
            "relation_id": item["relation_id"],
            "source_kind": item["source_kind"],
            "source_ref": item["source_ref"],
            "source_revision_id": item["source_revision_id"],
            "evidence_unit_id": item["evidence_unit_id"],
            "event_origin": item["event_origin"],
            "source_tier": item["source_tier"],
            "runtime_eligible": bool(item["runtime_eligible"]),
            "event_time": item["event_time"],
            "available_to_engine_at": item["available_to_engine_at"],
            "ingested_at": item["ingested_at"],
            "channel": item["channel"],
            "actor_person_id": item["actor_person_id"],
            "target_person_id": item["target_person_id"],
            "summary": item["summary"],
            "metadata": metadata,
            "boundary_key": boundary_key,
            "limit_respected": limit_respected,
            "processing_forced": processing_forced,
            "connection_continued": connection_continued,
            "source_basis": source_basis,
        }

    @staticmethod
    def _gate_manifest(gate: dict[str, Any]) -> dict[str, Any]:
        return {
            "gate_id": gate["gate_id"],
            "relation_id": gate["relation_id"],
            "gate_key": gate["gate_key"],
            "direction": gate["direction"],
            "gate_type": gate["gate_type"],
            "state": gate["state"],
            "consent_required": gate["consent_required"],
            "authority": gate["authority"],
            "source_event_id": gate["source_event_id"],
            "source_decision_id": gate["source_decision_id"],
            "confidence": gate["confidence"],
            "active": gate["active"],
            "version": gate["version"],
            "created_at": gate["created_at"],
            "updated_at": gate["updated_at"],
        }

    def _load(
        self,
        *,
        relation_id: str,
        source_event_id: str,
        gate_id: str,
        require_active_gate: bool,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        self.store.get_relation(relation_id)
        with self.store.connect() as con:
            event_row = con.execute(
                """
                SELECT * FROM evidence_events
                WHERE event_id=? AND relation_id=?
                """,
                (source_event_id, relation_id),
            ).fetchone()
            gate_row = con.execute(
                """
                SELECT * FROM gates
                WHERE gate_id=? AND relation_id=?
                """,
                (gate_id, relation_id),
            ).fetchone()
        if event_row is None:
            raise ValueError(ERROR + ": source event does not belong to relation")
        if gate_row is None:
            raise ValueError(ERROR + ": gate does not belong to relation")
        source = self._source_manifest(event_row)
        gate = self.store._gate(gate_row)
        if gate["authority"] != "boundary_consent":
            raise ValueError(ERROR + ": gate lacks Boundary/Consent authority")
        if gate["gate_type"] not in {"hard_boundary", "contextual_gate"}:
            raise ValueError(
                ERROR + ": boundary-respect receipt requires a restrictive boundary gate"
            )
        if gate["state"] not in {"closed", "conditional"}:
            raise ValueError(
                ERROR + ": boundary-respect receipt requires closed or conditional gate"
            )
        if source["boundary_key"] != gate["gate_key"]:
            raise ValueError(ERROR + ": source boundary_key does not match gate")
        if require_active_gate and not gate["active"]:
            raise ValueError(ERROR + ": evaluation requires active gate version")
        return source, self._gate_manifest(gate)

    @staticmethod
    def _classify(source: dict[str, Any]) -> tuple[bool, str, str]:
        respected = source["limit_respected"]
        forced = source["processing_forced"]
        continued = source["connection_continued"]

        if respected is not True or forced is True:
            return (
                False,
                "BOUNDARY_RESPECT_NOT_ESTABLISHED",
                "NO_CONTINUITY_CREDIT",
            )
        if continued is True:
            return (
                True,
                "BOUNDARY_RESPECT_CONTINUITY_SUPPORTED",
                "CONTINUITY_SUPPORTED",
            )
        if continued is False:
            return (
                False,
                "BOUNDARY_RESPECT_WITHOUT_CONTINUITY_SUPPORT",
                "NO_CONTINUITY_SUPPORT",
            )
        return (
            False,
            "BOUNDARY_RESPECT_OBSERVED_CONTINUITY_UNKNOWN",
            "UNKNOWN_PARTIAL_DATA",
        )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-257",
            "source_contract_class": "EXPLICIT-HISTORICAL-RULE",
            "source_evidence": "Historical manual reinforcement",
            "work_type": "ENGINE",
            "owner": "Relationship State/Boundary Interaction",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "boundary_consent_is_sole_gate_authority": True,
            "relationship_state_owns_continuity_interpretation": True,
            "boundary_respect_can_support_connection": True,
            "boundary_respect_guarantees_connection": False,
            "observed_connection_required_for_continuity_credit": True,
            "forced_processing_is_boundary_respect": False,
            "boundary_respect_requires_forced_processing": False,
            "connection_continuity_implies_behavioral_selection": False,
            "connection_continuity_implies_formal_selection": False,
            "connection_continuity_implies_relationship_title": False,
            "connection_continuity_implies_enactment": False,
            "connection_continuity_implies_consent": False,
            "boundary_respect_implies_deeper_selection": False,
            "boundary_respect_opens_gate": False,
            "boundary_respect_satisfies_gate": False,
            "boundary_respect_waives_limit": False,
            "boundary_respect_authorizes_probe": False,
            "boundary_respect_authorizes_escalation": False,
            "historical_boundary_respect_mutates_live_gate": False,
            "historical_boundary_respect_mutates_live_relationship_state": False,
            "historical_boundary_respect_self_promotes_current": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_behavioral_selection": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_relationship_title": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "source_and_gate_manifests_frozen": True,
            "later_gate_version_invalidates_prior_receipt": False,
            "cap_256_distress_discussion_guard_implemented_here": False,
            "cap_258_cuddle_domain_separation_implemented_here": False,
            "cap_259_private_affection_coregulation_implemented_here": False,
        }

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        source_event_id: str,
        gate_id: str,
        boundary_key: str,
        limit_respected: bool | None,
        processing_forced: bool | None,
        connection_continued: bool | None,
        continuity_supported: bool,
        result_state: str,
        status: str,
        source_manifest: dict[str, Any],
        gate_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "source_event_id": source_event_id,
                    "gate_id": gate_id,
                    "boundary_key": boundary_key,
                    "limit_respected": limit_respected,
                    "processing_forced": processing_forced,
                    "connection_continued": connection_continued,
                    "continuity_supported": continuity_supported,
                    "result_state": result_state,
                    "status": status,
                    "source_manifest": source_manifest,
                    "gate_manifest": gate_manifest,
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
        for key in (
            "limit_respected",
            "processing_forced",
            "connection_continued",
        ):
            if item[key] is not None:
                item[key] = bool(item[key])
        item["continuity_supported"] = bool(item["continuity_supported"])
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["gate_manifest"] = json.loads(item.pop("gate_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Relationship State/Boundary Interaction"
        item["gate_unchanged_by_evaluation"] = True
        item["selection_unchanged_by_evaluation"] = True
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        source_event_id: str,
        gate_id: str,
        note: str = "",
        require_active_gate: bool = True,
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        source_event_id = self._clean(source_event_id, 300)
        gate_id = self._clean(gate_id, 300)
        if not all((relation_id, source_event_id, gate_id)):
            raise ValueError(
                ERROR + ": relation_id, source_event_id, and gate_id are required"
            )

        source, gate = self._load(
            relation_id=relation_id,
            source_event_id=source_event_id,
            gate_id=gate_id,
            require_active_gate=require_active_gate,
        )
        continuity_supported, result_state, status = self._classify(source)
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            source_event_id=source_event_id,
            gate_id=gate_id,
            boundary_key=source["boundary_key"],
            limit_respected=source["limit_respected"],
            processing_forced=source["processing_forced"],
            connection_continued=source["connection_continued"],
            continuity_supported=continuity_supported,
            result_state=result_state,
            status=status,
            source_manifest=source,
            gate_manifest=gate,
        )
        fingerprint = self._fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM boundary_respect_continuity_evaluations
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

        evaluation_id = "rel-boundary-respect-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO boundary_respect_continuity_evaluations(
                    evaluation_id,relation_id,source_event_id,gate_id,
                    boundary_key,limit_respected,processing_forced,
                    connection_continued,continuity_supported,result_state,
                    status,source_manifest_json,gate_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    source_event_id,
                    gate_id,
                    source["boundary_key"],
                    (
                        None
                        if source["limit_respected"] is None
                        else int(source["limit_respected"])
                    ),
                    (
                        None
                        if source["processing_forced"] is None
                        else int(source["processing_forced"])
                    ),
                    (
                        None
                        if source["connection_continued"] is None
                        else int(source["connection_continued"])
                    ),
                    int(continuity_supported),
                    result_state,
                    status,
                    _json(source),
                    _json(gate),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    _now(),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM boundary_respect_continuity_evaluations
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
        continuity_supported: bool | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if continuity_supported is not None:
            if not isinstance(continuity_supported, bool):
                raise ValueError(ERROR + ": continuity_supported filter must be boolean")
            clauses.append("continuity_supported=?")
            args.append(int(continuity_supported))
        args.append(max(1, min(int(limit), 1000)))
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM boundary_respect_continuity_evaluations
                WHERE {" AND ".join(clauses)}
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [self._item(row) for row in rows]

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM boundary_respect_continuity_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        source = item["source_manifest"]
        gate = item["gate_manifest"]
        if not isinstance(source, dict):
            errors.append("source_manifest_not_object")
            source = {}
        if not isinstance(gate, dict):
            errors.append("gate_manifest_not_object")
            gate = {}

        if source.get("event_id") != item["source_event_id"]:
            errors.append("source_event_id_mismatch")
        if source.get("relation_id") != item["relation_id"]:
            errors.append("source_relation_mismatch")
        if gate.get("gate_id") != item["gate_id"]:
            errors.append("gate_id_mismatch")
        if gate.get("relation_id") != item["relation_id"]:
            errors.append("gate_relation_mismatch")
        if source.get("boundary_key") != item["boundary_key"]:
            errors.append("boundary_key_mismatch")
        if gate.get("gate_key") != item["boundary_key"]:
            errors.append("gate_boundary_key_mismatch")
        if gate.get("authority") != "boundary_consent":
            errors.append("invalid_gate_authority")
        if gate.get("gate_type") not in {"hard_boundary", "contextual_gate"}:
            errors.append("invalid_boundary_gate_type")
        if gate.get("state") not in {"closed", "conditional"}:
            errors.append("invalid_boundary_gate_state")

        metadata = source.get("metadata")
        if (
            not isinstance(metadata, dict)
            or metadata.get("boundary_respect_observation") is not True
            or not source.get("source_basis")
        ):
            errors.append("invalid_boundary_respect_source")

        for key in (
            "limit_respected",
            "processing_forced",
            "connection_continued",
        ):
            if source.get(key) != item[key]:
                errors.append(key + "_mismatch")

        expected_supported, expected_result, expected_status = self._classify(source)
        if item["continuity_supported"] != expected_supported:
            errors.append("continuity_supported_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            source_event_id=item["source_event_id"],
            gate_id=item["gate_id"],
            boundary_key=item["boundary_key"],
            limit_respected=item["limit_respected"],
            processing_forced=item["processing_forced"],
            connection_continued=item["connection_continued"],
            continuity_supported=item["continuity_supported"],
            result_state=item["result_state"],
            status=item["status"],
            source_manifest=source,
            gate_manifest=gate,
        )
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            source_manifest_sha256=expected_hash,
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
            "continuity_supported": item["continuity_supported"],
            "selection_changed_by_evaluation": False,
            "gate_changed_by_evaluation": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "BoundaryRespectContinuityEngine",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
]
