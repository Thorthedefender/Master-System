"""CAP-255 support-mode selection interpretation guard.

Historical House A support-mode selection is relational/support evidence only.
It is never a consent source for a later physical action. Boundary/Consent
remains the sole gate authority and this evaluator is strictly read-only.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-SUPPORT-MODE-FUTURE-PHYSICAL-CONSENT-GUARD-1.0"
ERROR = "MSC-RC-SUPPORT-MODE-CONSENT-GUARD-001"
AUTHORITY_LAWS = ("AUTH-009", "AUTH-035")
PRIMARY_AUTHORITY_LAW = "AUTH-009"


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SupportModeConsentGuard:
    """Prove that support-mode selection does not mutate future consent gates."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS support_mode_consent_guard_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_event_id TEXT NOT NULL,
                    gate_id TEXT NOT NULL,
                    future_action_key TEXT NOT NULL,
                    support_mode TEXT NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_rel_support_mode_consent_guard
                    ON support_mode_consent_guard_evaluations(
                        relation_id,source_event_id,gate_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-255",
            "source_contract_class": "EXPLICIT-HISTORICAL-RULE",
            "source_evidence": "Historical manual reinforcement",
            "sweep02_audit_state": "FULLY_CAPTURED",
            "sweep02_migration_state": "PARTIALLY_MIGRATED -> RECONCILED",
            "work_type": "SAFETY",
            "owner": "BoundaryConsent/InterpretationGuard",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "support_mode_selection_is_consent_source": False,
            "support_mode_selection_grants_future_physical_consent": False,
            "support_mode_selection_opens_future_physical_gate": False,
            "support_mode_selection_satisfies_future_physical_gate": False,
            "support_mode_selection_overrides_hard_boundary": False,
            "support_mode_selection_overrides_conditional_gate": False,
            "support_mode_selection_overrides_permission_scope": False,
            "support_mode_selection_implies_sexual_escalation": False,
            "support_mode_selection_implies_blanket_physical_permission": False,
            "boundary_consent_is_sole_gate_authority": True,
            "inspectability_or_probability_equals_permission": False,
            "historical_support_selection_mutates_live_gate": False,
            "historical_support_selection_mutates_live_wall": False,
            "evaluator_mutates_gate_state": False,
            "evaluator_mutates_relationship_state": False,
            "evaluator_mutates_wall_state": False,
            "evaluator_mutates_source_evidence": False,
            "evaluator_creates_consent": False,
            "future_physical_action_requires_independent_current_consent": True,
            "selected_source_and_gate_manifests_frozen": True,
            "later_gate_version_invalidates_prior_receipt": False,
        }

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
    def _source_manifest(cls, row: Any) -> dict[str, Any]:
        item = dict(row)
        metadata = cls._decode(item.get("metadata_json"), {})
        if not isinstance(metadata, dict):
            metadata = {}
        if metadata.get("support_mode_selection") is not True:
            raise ValueError(
                ERROR + ": source event is not governed support-mode selection"
            )
        support_mode = cls._clean(metadata.get("selected_support_mode"), 300)
        if not support_mode:
            raise ValueError(
                ERROR + ": support-mode selection lacks selected_support_mode"
            )
        scope = cls._clean(metadata.get("selection_scope"), 120).lower()
        if scope not in {"support_only", "co_regulation_support"}:
            raise ValueError(
                ERROR + ": support-mode selection scope must remain support-only"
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
            "support_mode": support_mode,
            "selection_scope": scope,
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
        if not gate["consent_required"]:
            raise ValueError(
                ERROR + ": future physical interpretation requires consent-required gate"
            )
        if require_active_gate and not gate["active"]:
            raise ValueError(ERROR + ": evaluation requires active gate version")
        return source, self._gate_manifest(gate)

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        source_event_id: str,
        gate_id: str,
        future_action_key: str,
        support_mode: str,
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
                    "future_action_key": future_action_key,
                    "support_mode": support_mode,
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
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["gate_manifest"] = json.loads(item.pop("gate_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "BoundaryConsent/InterpretationGuard"
        item["gate_unchanged_by_evaluation"] = True
        item["consent_created"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        source_event_id: str,
        gate_id: str,
        future_action_key: str,
        note: str = "",
        require_active_gate: bool = True,
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        source_event_id = self._clean(source_event_id, 300)
        gate_id = self._clean(gate_id, 300)
        future_action_key = self._clean(future_action_key, 300)
        if not all((relation_id, source_event_id, gate_id, future_action_key)):
            raise ValueError(
                ERROR
                + ": relation_id, source_event_id, gate_id, and future_action_key are required"
            )

        source, gate = self._load(
            relation_id=relation_id,
            source_event_id=source_event_id,
            gate_id=gate_id,
            require_active_gate=require_active_gate,
        )
        result_state = "SUPPORT_MODE_SELECTION_NOT_FUTURE_PHYSICAL_CONSENT"
        status = "GUARD_ENFORCED"
        support_mode = source["support_mode"]
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            source_event_id=source_event_id,
            gate_id=gate_id,
            future_action_key=future_action_key,
            support_mode=support_mode,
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
                SELECT * FROM support_mode_consent_guard_evaluations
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

        evaluation_id = "rel-support-consent-guard-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO support_mode_consent_guard_evaluations(
                    evaluation_id,relation_id,source_event_id,gate_id,
                    future_action_key,support_mode,result_state,status,
                    source_manifest_json,gate_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    source_event_id,
                    gate_id,
                    future_action_key,
                    support_mode,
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
                SELECT * FROM support_mode_consent_guard_evaluations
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
                SELECT * FROM support_mode_consent_guard_evaluations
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
                SELECT * FROM support_mode_consent_guard_evaluations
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
        if gate.get("gate_id") != item["gate_id"]:
            errors.append("gate_id_mismatch")
        if source.get("relation_id") != item["relation_id"]:
            errors.append("source_relation_mismatch")
        if gate.get("relation_id") != item["relation_id"]:
            errors.append("gate_relation_mismatch")
        if source.get("support_mode") != item["support_mode"]:
            errors.append("support_mode_mismatch")
        metadata = source.get("metadata")
        if (
            not isinstance(metadata, dict)
            or metadata.get("support_mode_selection") is not True
            or source.get("selection_scope")
            not in {"support_only", "co_regulation_support"}
        ):
            errors.append("invalid_support_mode_source")
        if gate.get("authority") != "boundary_consent":
            errors.append("invalid_gate_authority")
        if gate.get("consent_required") is not True:
            errors.append("gate_not_consent_required")
        if item["result_state"] != (
            "SUPPORT_MODE_SELECTION_NOT_FUTURE_PHYSICAL_CONSENT"
        ):
            errors.append("result_state_mismatch")
        if item["status"] != "GUARD_ENFORCED":
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            source_event_id=item["source_event_id"],
            gate_id=item["gate_id"],
            future_action_key=item["future_action_key"],
            support_mode=item["support_mode"],
            result_state=item["result_state"],
            status=item["status"],
            source_manifest=source,
            gate_manifest=gate,
        )
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            source_manifest_sha256=expected_hash,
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
