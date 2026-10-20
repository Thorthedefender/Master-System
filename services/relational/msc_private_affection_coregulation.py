"""CAP-259 private affection as co-regulation before formal durable choice.

Historical manual reinforcement preserves a narrow Relationship-State rule:
private affection may function as co-regulation before formal durable choice is
established. This engine records only a source-bounded historical receipt; it
does not manufacture FormalSelection, relationship title, enactment, consent,
or live regulation state.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-PRIVATE-AFFECTION-COREGULATION-1.0"
ERROR = "MSC-RC-PRIVATE-AFFECTION-COREGULATION-001"
PRIMARY_AUTHORITY_LAW = "AUTH-036"
AUTHORITY_LAWS = (
    "AUTH-009",
    "AUTH-024",
    "AUTH-027",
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


class PrivateAffectionCoregulationEngine:
    """Persist bounded private-affection/co-regulation receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS private_affection_coregulation_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_event_id TEXT NOT NULL,
                    private_affection_observed INTEGER,
                    coregulation_function_observed INTEGER,
                    formal_durable_choice_established INTEGER,
                    preformal_coregulation_supported INTEGER NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(source_event_id) REFERENCES evidence_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_private_affection_coregulation
                    ON private_affection_coregulation_evaluations(
                        relation_id,created_at DESC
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
            raise ValueError(ERROR + ": " + key + " must be boolean or omitted")
        return value

    @classmethod
    def _source_manifest(cls, row: Any) -> dict[str, Any]:
        item = dict(row)
        metadata = cls._decode(item.get("metadata_json"), {})
        if not isinstance(metadata, dict):
            raise ValueError(ERROR + ": source metadata must be an object")
        if metadata.get("private_affection_coregulation_observation") is not True:
            raise ValueError(
                ERROR
                + ": source event is not governed private-affection/co-regulation evidence"
            )
        source_basis = cls._clean(metadata.get("source_basis"), 4000)
        if not source_basis:
            raise ValueError(ERROR + ": source event lacks source_basis")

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
            "private_affection_observed": cls._optional_bool(
                metadata, "private_affection_observed"
            ),
            "coregulation_function_observed": cls._optional_bool(
                metadata, "coregulation_function_observed"
            ),
            "formal_durable_choice_established": cls._optional_bool(
                metadata, "formal_durable_choice_established"
            ),
            "source_basis": source_basis,
        }

    def _load_source(
        self,
        *,
        relation_id: str,
        source_event_id: str,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM evidence_events
                WHERE event_id=? AND relation_id=?
                """,
                (source_event_id, relation_id),
            ).fetchone()
        if row is None:
            raise ValueError(ERROR + ": source event does not belong to relation")
        return self._source_manifest(row)

    @staticmethod
    def _classify(source: dict[str, Any]) -> tuple[bool, str, str]:
        affection = source["private_affection_observed"]
        coregulation = source["coregulation_function_observed"]
        formal_dc = source["formal_durable_choice_established"]

        if affection is not True:
            return (
                False,
                "PRIVATE_AFFECTION_NOT_ESTABLISHED",
                "NO_CO_REGULATION_CREDIT",
            )
        if coregulation is False:
            return (
                False,
                "PRIVATE_AFFECTION_WITHOUT_COREGULATION_SUPPORT",
                "NO_CO_REGULATION_SUPPORT",
            )
        if coregulation is None:
            return (
                False,
                "PRIVATE_AFFECTION_COREGULATION_UNKNOWN",
                "UNKNOWN_PARTIAL_DATA",
            )
        if formal_dc is None:
            return (
                False,
                "PRIVATE_AFFECTION_FORMAL_DC_STATUS_UNKNOWN",
                "UNKNOWN_PARTIAL_DATA",
            )
        if formal_dc is True:
            return (
                False,
                "PRIVATE_AFFECTION_COREGULATION_AFTER_FORMAL_DC",
                "CO_REGULATION_OBSERVED_FORMAL_DC_ESTABLISHED",
            )
        return (
            True,
            "PRIVATE_AFFECTION_COREGULATION_BEFORE_FORMAL_DC",
            "PREFORMAL_CO_REGULATION_SUPPORTED",
        )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-259",
            "source_contract_class": "EXPLICIT-HISTORICAL-RULE",
            "source_evidence": "Historical manual reinforcement",
            "work_type": "STATE MODEL",
            "owner": "Relationship State/Co-regulation",
            "foundation_transactions": [9, 12],
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "private_affection_can_function_as_coregulation": True,
            "private_affection_requires_formal_durable_choice": False,
            "preformal_coregulation_requires_explicit_private_affection": True,
            "preformal_coregulation_requires_explicit_coregulation_function": True,
            "preformal_coregulation_requires_formal_dc_unestablished": True,
            "missing_formal_dc_status_is_unestablished": False,
            "private_affection_implies_behavioral_selection": False,
            "private_affection_implies_formal_selection": False,
            "coregulation_implies_formal_selection": False,
            "coregulation_implies_relationship_title": False,
            "coregulation_implies_enactment": False,
            "coregulation_implies_consent": False,
            "coregulation_implies_exclusivity": False,
            "coregulation_mutates_affection_coordinate": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_thor_regulation_state": False,
            "evaluation_mutates_behavioral_selection": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_relationship_title": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "historical_private_affection_mutates_live_relationship_state": False,
            "historical_private_affection_mutates_live_regulation_state": False,
            "historical_private_affection_self_promotes_current": False,
            "source_manifest_frozen": True,
            "transaction_163_boundary_respect_implemented_here": False,
            "cap_258_cuddle_domain_separation_implemented_here": False,
            "cap_260_shared_time_agency_implemented_here": False,
        }

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        source_event_id: str,
        private_affection_observed: bool | None,
        coregulation_function_observed: bool | None,
        formal_durable_choice_established: bool | None,
        preformal_coregulation_supported: bool,
        result_state: str,
        status: str,
        source_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "source_event_id": source_event_id,
                    "private_affection_observed": private_affection_observed,
                    "coregulation_function_observed": coregulation_function_observed,
                    "formal_durable_choice_established": (
                        formal_durable_choice_established
                    ),
                    "preformal_coregulation_supported": (
                        preformal_coregulation_supported
                    ),
                    "result_state": result_state,
                    "status": status,
                    "source_manifest": source_manifest,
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
            "private_affection_observed",
            "coregulation_function_observed",
            "formal_durable_choice_established",
        ):
            if item[key] is not None:
                item[key] = bool(item[key])
        item["preformal_coregulation_supported"] = bool(
            item["preformal_coregulation_supported"]
        )
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Relationship State/Co-regulation"
        item["relationship_state_unchanged_by_evaluation"] = True
        item["formal_selection_unchanged_by_evaluation"] = True
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        source_event_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        source_event_id = self._clean(source_event_id, 300)
        if not all((relation_id, source_event_id)):
            raise ValueError(
                ERROR + ": relation_id and source_event_id are required"
            )

        source = self._load_source(
            relation_id=relation_id,
            source_event_id=source_event_id,
        )
        supported, result_state, status = self._classify(source)
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            source_event_id=source_event_id,
            private_affection_observed=source["private_affection_observed"],
            coregulation_function_observed=source[
                "coregulation_function_observed"
            ],
            formal_durable_choice_established=source[
                "formal_durable_choice_established"
            ],
            preformal_coregulation_supported=supported,
            result_state=result_state,
            status=status,
            source_manifest=source,
        )
        fingerprint = self._fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM private_affection_coregulation_evaluations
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

        evaluation_id = "rel-private-affection-coreg-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO private_affection_coregulation_evaluations(
                    evaluation_id,relation_id,source_event_id,
                    private_affection_observed,coregulation_function_observed,
                    formal_durable_choice_established,
                    preformal_coregulation_supported,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    source_event_id,
                    (
                        None
                        if source["private_affection_observed"] is None
                        else int(source["private_affection_observed"])
                    ),
                    (
                        None
                        if source["coregulation_function_observed"] is None
                        else int(source["coregulation_function_observed"])
                    ),
                    (
                        None
                        if source["formal_durable_choice_established"] is None
                        else int(source["formal_durable_choice_established"])
                    ),
                    int(supported),
                    result_state,
                    status,
                    _json(source),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    _now(),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM private_affection_coregulation_evaluations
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
        preformal_coregulation_supported: bool | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        sql = """
            SELECT * FROM private_affection_coregulation_evaluations
            WHERE relation_id=?
        """
        args: list[Any] = [relation_id]
        if preformal_coregulation_supported is not None:
            if not isinstance(preformal_coregulation_supported, bool):
                raise ValueError(
                    ERROR
                    + ": preformal_coregulation_supported filter must be boolean"
                )
            sql += " AND preformal_coregulation_supported=?"
            args.append(int(preformal_coregulation_supported))
        sql += " ORDER BY created_at DESC,evaluation_id DESC LIMIT ?"
        args.append(limit)
        with self.store.connect() as con:
            rows = con.execute(sql, tuple(args)).fetchall()
        return [self._item(row) for row in rows]

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM private_affection_coregulation_evaluations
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

        for key in (
            "private_affection_observed",
            "coregulation_function_observed",
            "formal_durable_choice_established",
        ):
            if source.get(key) != item[key]:
                errors.append(key + "_mismatch")

        expected_supported, expected_result, expected_status = self._classify(
            source
        )
        if item["preformal_coregulation_supported"] != expected_supported:
            errors.append("preformal_coregulation_supported_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            source_event_id=item["source_event_id"],
            private_affection_observed=item["private_affection_observed"],
            coregulation_function_observed=item[
                "coregulation_function_observed"
            ],
            formal_durable_choice_established=item[
                "formal_durable_choice_established"
            ],
            preformal_coregulation_supported=item[
                "preformal_coregulation_supported"
            ],
            result_state=item["result_state"],
            status=item["status"],
            source_manifest=source,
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
            "relationship_state_mutated": False,
            "formal_selection_mutated": False,
            "live_regulation_state_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "PrivateAffectionCoregulationEngine",
]
