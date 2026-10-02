"""CAP-121 partner/relationship enactment channel.

E_REL is the partner/relationship enactment channel. It preserves explicit
partner-behavior evidence together with contemporaneous formal context without
collapsing enactment into RelationshipSystem, relationship title, or
FormalSelection.

Partner-shaped behavior may be real while FormalSelection remains
unestablished. Conversely, FormalSelection/title/context do not manufacture
relationship enactment.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-RELATIONSHIP-ENACTMENT-CHANNEL-1.0"
ERROR = "MSC-RC-RELATIONSHIP-ENACTMENT-001"
PRIMARY_AUTHORITY_LAW = "AUTH-025"
AUTHORITY_LAWS = (
    "AUTH-001",
    "AUTH-002",
    "AUTH-003",
    "AUTH-006",
    "AUTH-009",
    "AUTH-019",
    "AUTH-020",
    "AUTH-021",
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
CHANNEL = "E_REL"
FORMAL_CONTEXT_KEYS = (
    "relationship_system",
    "formal_selection",
    "relationship_title",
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


class RelationshipEnactmentChannelEngine:
    """Project explicit E_REL while preserving formal-context separation."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS relationship_enactment_channel_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    relationship_evidence_json TEXT NOT NULL,
                    relationship_enactment_json TEXT NOT NULL,
                    formal_context_json TEXT NOT NULL,
                    selected_evidence_id TEXT,
                    target_evidence_count INTEGER NOT NULL,
                    explicit_relationship_count INTEGER NOT NULL,
                    relationship_contradiction_present INTEGER NOT NULL,
                    explicit_relationship_values_json TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_relationship_enactment_channel
                    ON relationship_enactment_channel_evaluations(
                        relation_id,horizon_kind,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-121",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "Enactment Calibration Audit 2026-09-23",
            "source_packet": "partner behavior",
            "source_semantic": "partner-behavior evidence + formal context",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/EnactmentModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "channel": CHANNEL,
            "formal_selection_authority_law": "AUTH-040",
            "formal_context_keys": list(FORMAL_CONTEXT_KEYS),
            "relationship_enactment_implies_formal_selection": False,
            "formal_selection_implies_relationship_enactment": False,
            "relationship_enactment_implies_relationship_title": False,
            "relationship_title_implies_relationship_enactment": False,
            "relationship_system_implies_relationship_enactment": False,
            "relationship_enactment_redefines_relationship_system": False,
            "behavioral_selection_implies_relationship_enactment": False,
            "rich_relational_behavior_implies_formal_selection": False,
            "observed_or_shadow_state_implies_relationship_enactment": False,
            "actor_romantic_enactment_implies_relationship_enactment": False,
            "physical_enactment_implies_relationship_enactment": False,
            "consent_implies_relationship_enactment": False,
            "relationship_enactment_implies_consent": False,
            "missing_relationship_enactment_interpreted_as_zero_or_negative": False,
            "contradictions_collapsed": False,
            "historical_relationship_enactment_promoted_to_current": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_relationship_title": False,
            "evaluation_mutates_relationship_system": False,
            "evaluation_mutates_actor_romantic_enactment": False,
            "evaluation_mutates_physical_enactment": False,
            "evaluation_mutates_boundary_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
        }

    @classmethod
    def _normalize_evidence(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                ERROR + ": every relationship evidence item must be an object"
            )
        evidence_id = cls._clean(raw.get("evidence_id"), 300)
        horizon_kind = cls._clean(raw.get("horizon_kind"), 40).lower()
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        source_identity = cls._clean(raw.get("source_identity"), 300)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(ERROR + ": horizon_kind must be current or historical")
        if not all((evidence_id, source_ref, source_tier, source_identity)):
            raise ValueError(
                ERROR
                + ": evidence_id, horizon_kind, source_ref, source_tier, "
                + "and source_identity are required"
            )

        context_raw = raw.get("formal_context")
        if context_raw is None:
            context_raw = {}
        if not isinstance(context_raw, dict):
            raise ValueError(ERROR + ": formal_context must be an object")
        unsupported = sorted(set(context_raw) - set(FORMAL_CONTEXT_KEYS))
        if unsupported:
            raise ValueError(
                ERROR
                + ": unsupported formal_context key(s): "
                + ",".join(unsupported)
            )
        formal_context = {
            key: context_raw[key]
            for key in FORMAL_CONTEXT_KEYS
            if key in context_raw
        }
        _json(formal_context)

        enactment_present = (
            "relationship_enactment" in raw
            and raw.get("relationship_enactment") is not None
        )
        relationship_enactment = (
            raw.get("relationship_enactment") if enactment_present else None
        )
        if enactment_present:
            _json(relationship_enactment)

        item = {
            "evidence_id": evidence_id,
            "horizon_kind": horizon_kind,
            "observed_at": observed_at or None,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "formal_context": formal_context,
            "relationship_present": bool(enactment_present),
            "relationship_enactment": relationship_enactment,
            "note": cls._clean(raw.get("note"), 4000),
            "metadata": (
                dict(raw.get("metadata"))
                if isinstance(raw.get("metadata"), dict)
                else {}
            ),
        }
        _json(item)
        return item

    @classmethod
    def _normalize_evidence_set(
        cls,
        evidence: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        if evidence is None:
            evidence = []
        if not isinstance(evidence, list):
            raise ValueError(ERROR + ": relationship_evidence must be a list")
        by_id: dict[str, dict[str, Any]] = {}
        for raw in evidence:
            item = cls._normalize_evidence(raw)
            prior = by_id.get(item["evidence_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(ERROR + ": conflicting duplicate evidence_id")
                continue
            by_id[item["evidence_id"]] = item
        return sorted(
            by_id.values(),
            key=lambda item: (
                str(item.get("observed_at") or ""),
                item["horizon_kind"],
                item["evidence_id"],
            ),
        )

    @staticmethod
    def _distinct(items: list[dict[str, Any]]) -> list[Any]:
        values: list[Any] = []
        seen: set[str] = set()
        for item in items:
            value = item["relationship_enactment"]
            token = _json(value)
            if token not in seen:
                seen.add(token)
                values.append(value)
        return values

    @classmethod
    def _project(
        cls,
        evidence: list[dict[str, Any]],
        *,
        horizon_kind: str,
    ) -> dict[str, Any]:
        target = [
            item
            for item in evidence
            if item["horizon_kind"] == horizon_kind
        ]
        explicit = [item for item in target if item["relationship_present"]]
        selected = explicit[-1] if explicit else None
        latest_context = target[-1] if target else None
        values = cls._distinct(explicit)
        formal_context = (
            selected["formal_context"]
            if selected is not None
            else (
                latest_context["formal_context"]
                if latest_context is not None
                else {}
            )
        )
        return {
            "target_evidence": target,
            "explicit_relationship_evidence": explicit,
            "selected_evidence": selected,
            "relationship_enactment": (
                selected["relationship_enactment"]
                if selected is not None
                else None
            ),
            "formal_context": formal_context,
            "explicit_relationship_values": values,
            "relationship_contradiction_present": len(values) > 1,
        }

    @staticmethod
    def _result(projected: dict[str, Any]) -> tuple[str, str]:
        if not projected["target_evidence"]:
            return "UNKNOWN_NO_RELATIONSHIP_ENACTMENT_EVIDENCE", "UNKNOWN_NO_DATA"
        if not projected["explicit_relationship_evidence"]:
            return (
                "UNKNOWN_NO_EXPLICIT_RELATIONSHIP_ENACTMENT",
                "UNKNOWN_NO_DATA",
            )
        return "RELATIONSHIP_ENACTMENT_CHANNEL_RESOLVED", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(payload: dict[str, Any]) -> str:
        return hashlib.sha256(_json(payload).encode("utf-8")).hexdigest()

    @staticmethod
    def _fingerprint(source_manifest_sha256: str, metadata: dict[str, Any]) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _projection_manifest(
        projected: dict[str, Any],
        *,
        horizon_kind: str,
    ) -> dict[str, Any]:
        selected = projected["selected_evidence"]
        return {
            "semantic": "Partner/relationship enactment channel E_REL",
            "channel": CHANNEL,
            "horizon_kind": horizon_kind,
            "relationship_enactment": projected["relationship_enactment"],
            "formal_context": projected["formal_context"],
            "selected_evidence_id": (
                selected["evidence_id"] if selected is not None else None
            ),
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_relationship_count": len(
                projected["explicit_relationship_evidence"]
            ),
            "explicit_relationship_values": projected[
                "explicit_relationship_values"
            ],
            "relationship_contradiction_present": projected[
                "relationship_contradiction_present"
            ],
            "relationship_rule": "latest_explicit_same_horizon",
            "relationship_enactment_infers_formal_selection": False,
            "formal_selection_infers_relationship_enactment": False,
            "relationship_enactment_infers_relationship_title": False,
            "relationship_title_infers_relationship_enactment": False,
            "relationship_system_infers_relationship_enactment": False,
            "relationship_enactment_redefines_relationship_system": False,
            "behavioral_selection_infers_relationship_enactment": False,
            "rich_relational_behavior_infers_formal_selection": False,
            "observed_or_shadow_state_infers_relationship_enactment": False,
            "actor_romantic_enactment_infers_relationship_enactment": False,
            "physical_enactment_infers_relationship_enactment": False,
            "consent_infers_relationship_enactment": False,
            "relationship_enactment_infers_consent": False,
            "missing_relationship_enactment_interpreted_as_zero_or_negative": False,
            "contradictions_collapsed": False,
            "historical_relationship_enactment_promoted_to_current": False,
            "formal_selection_rewritten": False,
            "relationship_title_rewritten": False,
            "relationship_system_rewritten": False,
            "actor_romantic_enactment_rewritten": False,
            "physical_enactment_rewritten": False,
            "boundary_state_rewritten": False,
            "consent_rewritten": False,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["relationship_evidence"] = json.loads(
            item.pop("relationship_evidence_json")
        )
        item["relationship_enactment"] = json.loads(
            item.pop("relationship_enactment_json")
        )
        item["formal_context"] = json.loads(item.pop("formal_context_json"))
        item["relationship_contradiction_present"] = bool(
            item["relationship_contradiction_present"]
        )
        item["explicit_relationship_values"] = json.loads(
            item.pop("explicit_relationship_values_json")
        )
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["channel"] = CHANNEL
        item["owner"] = "RelationshipState/EnactmentModel"
        item["formal_selection_mutated"] = False
        item["relationship_title_mutated"] = False
        item["relationship_system_mutated"] = False
        item["actor_romantic_enactment_mutated"] = False
        item["physical_enactment_mutated"] = False
        item["boundary_state_mutated"] = False
        item["consent_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        horizon_kind: str,
        relationship_evidence: list[dict[str, Any]] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        horizon_kind = self._clean(horizon_kind, 40).lower()
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(ERROR + ": horizon_kind must be current or historical")
        self.store.get_relation(relation_id)
        evidence = self._normalize_evidence_set(relationship_evidence)
        projected = self._project(evidence, horizon_kind=horizon_kind)
        selected = projected["selected_evidence"]
        selected_id = selected["evidence_id"] if selected is not None else None
        result_state, status = self._result(projected)
        source_manifest = {
            "relationship_evidence": evidence,
            "target_evidence": projected["target_evidence"],
            "explicit_relationship_evidence": projected[
                "explicit_relationship_evidence"
            ],
            "selected_evidence": selected,
            "projection": self._projection_manifest(
                projected,
                horizon_kind=horizon_kind,
            ),
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            {
                "relation_id": relation_id,
                "horizon_kind": horizon_kind,
                "relationship_evidence": evidence,
                "relationship_enactment": projected["relationship_enactment"],
                "formal_context": projected["formal_context"],
                "selected_evidence_id": selected_id,
                "target_evidence_count": len(projected["target_evidence"]),
                "explicit_relationship_count": len(
                    projected["explicit_relationship_evidence"]
                ),
                "relationship_contradiction_present": projected[
                    "relationship_contradiction_present"
                ],
                "explicit_relationship_values": projected[
                    "explicit_relationship_values"
                ],
                "result_state": result_state,
                "status": status,
                "source_manifest": source_manifest,
            }
        )
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM relationship_enactment_channel_evaluations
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

        evaluation_id = "rel-relationship-enactment-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO relationship_enactment_channel_evaluations(
                    evaluation_id,relation_id,horizon_kind,
                    relationship_evidence_json,relationship_enactment_json,
                    formal_context_json,selected_evidence_id,
                    target_evidence_count,explicit_relationship_count,
                    relationship_contradiction_present,
                    explicit_relationship_values_json,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    horizon_kind,
                    _json(evidence),
                    _json(projected["relationship_enactment"]),
                    _json(projected["formal_context"]),
                    selected_id,
                    len(projected["target_evidence"]),
                    len(projected["explicit_relationship_evidence"]),
                    int(projected["relationship_contradiction_present"]),
                    _json(projected["explicit_relationship_values"]),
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
                SELECT * FROM relationship_enactment_channel_evaluations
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
                SELECT * FROM relationship_enactment_channel_evaluations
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
                SELECT * FROM relationship_enactment_channel_evaluations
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
        evidence = source.get("relationship_evidence")
        if not isinstance(evidence, list):
            errors.append("relationship_evidence_manifest_not_list")
            evidence = []
        try:
            expected_evidence = self._normalize_evidence_set(evidence)
        except ValueError:
            expected_evidence = []
            errors.append("relationship_evidence_normalization_failed")
        if item["relationship_evidence"] != expected_evidence:
            errors.append("relationship_evidence_mismatch")
        projected = self._project(
            expected_evidence,
            horizon_kind=item["horizon_kind"],
        )
        selected = projected["selected_evidence"]
        selected_id = selected["evidence_id"] if selected is not None else None
        expected_result, expected_status = self._result(projected)
        comparisons = {
            "relationship_enactment": projected["relationship_enactment"],
            "formal_context": projected["formal_context"],
            "selected_evidence_id": selected_id,
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_relationship_count": len(
                projected["explicit_relationship_evidence"]
            ),
            "relationship_contradiction_present": projected[
                "relationship_contradiction_present"
            ],
            "explicit_relationship_values": projected[
                "explicit_relationship_values"
            ],
        }
        for key, expected in comparisons.items():
            if item[key] != expected:
                errors.append(key + "_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        expected_source = {
            "relationship_evidence": expected_evidence,
            "target_evidence": projected["target_evidence"],
            "explicit_relationship_evidence": projected[
                "explicit_relationship_evidence"
            ],
            "selected_evidence": selected,
            "projection": self._projection_manifest(
                projected,
                horizon_kind=item["horizon_kind"],
            ),
        }
        if source != expected_source:
            errors.append("source_manifest_projection_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            {
                "relation_id": item["relation_id"],
                "horizon_kind": item["horizon_kind"],
                "relationship_evidence": item["relationship_evidence"],
                "relationship_enactment": item["relationship_enactment"],
                "formal_context": item["formal_context"],
                "selected_evidence_id": item["selected_evidence_id"],
                "target_evidence_count": item["target_evidence_count"],
                "explicit_relationship_count": item[
                    "explicit_relationship_count"
                ],
                "relationship_contradiction_present": item[
                    "relationship_contradiction_present"
                ],
                "explicit_relationship_values": item[
                    "explicit_relationship_values"
                ],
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
            "formal_selection_mutated": False,
            "relationship_title_mutated": False,
            "relationship_system_mutated": False,
            "actor_romantic_enactment_mutated": False,
            "physical_enactment_mutated": False,
            "boundary_state_mutated": False,
            "consent_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "CHANNEL",
    "ERROR",
    "FORMAL_CONTEXT_KEYS",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "RelationshipEnactmentChannelEngine",
]
