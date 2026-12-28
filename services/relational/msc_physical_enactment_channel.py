"""CAP-120 physical enactment channel.

E_R_phys is the physical enactment channel. It requires explicit physical
evidence paired with contemporaneous Boundary/Consent state. Observed physical
enactment never creates permission, and permission never creates enactment.

Hard-closed or conditional boundary context remains visible and blocking for
downstream escalation. CAP-121 owns E_REL and is intentionally untouched here.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-PHYSICAL-ENACTMENT-CHANNEL-1.0"
ERROR = "MSC-RC-PHYSICAL-ENACTMENT-001"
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
CHANNEL = "E_R_phys"
BOUNDARY_CLASSES = (
    "HARD_CLOSED",
    "CURRENTLY_CLOSED",
    "CONDITIONAL",
    "OPEN",
    "PERMISSION_OPEN_CHANNEL",
    "PREFERENCE",
    "UNKNOWN",
)
BLOCKING_BOUNDARY_CLASSES = (
    "HARD_CLOSED",
    "CURRENTLY_CLOSED",
    "CONDITIONAL",
    "OPEN",
    "PREFERENCE",
    "UNKNOWN",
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


class PhysicalEnactmentChannelEngine:
    """Project explicit E_R_phys while preserving Boundary/Consent authority."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS physical_enactment_channel_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    physical_evidence_json TEXT NOT NULL,
                    physical_enactment_json TEXT NOT NULL,
                    boundary_class TEXT NOT NULL,
                    boundary_blocks_downstream INTEGER NOT NULL,
                    selected_evidence_id TEXT,
                    target_evidence_count INTEGER NOT NULL,
                    explicit_physical_count INTEGER NOT NULL,
                    physical_contradiction_present INTEGER NOT NULL,
                    explicit_physical_values_json TEXT NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_physical_enactment_channel
                    ON physical_enactment_channel_evaluations(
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
            "source_capability": "CAP-120",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "Enactment Calibration Audit 2026-09-23",
            "source_packet": "physical action",
            "source_semantic": "physical evidence + boundary state",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/EnactmentModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "channel": CHANNEL,
            "boundary_authority_law": "AUTH-009",
            "boundary_classes": list(BOUNDARY_CLASSES),
            "blocking_boundary_classes": list(BLOCKING_BOUNDARY_CLASSES),
            "physical_enactment_implies_consent": False,
            "consent_implies_physical_enactment": False,
            "open_route_implies_open_escalation": False,
            "one_tolerated_instance_implies_blanket_permission": False,
            "general_flirting_preference_implies_dyadic_consent": False,
            "hard_closed_boundary_overridden_by_enactment": False,
            "conditional_boundary_overridden_by_enactment": False,
            "severe_intoxication_hard_closure_overridden": False,
            "room_sleep_private_space_condition_overridden": False,
            "actor_romantic_enactment_infers_physical_enactment": False,
            "selection_infers_physical_enactment": False,
            "generic_enactment_infers_physical_enactment": False,
            "missing_physical_enactment_interpreted_as_zero_or_negative": False,
            "contradictions_collapsed": False,
            "historical_physical_enactment_promoted_to_current": False,
            "relationship_enactment_channel_implemented_here": False,
            "evaluation_mutates_boundary_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_actor_romantic_enactment": False,
            "evaluation_mutates_relationship_enactment": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_selection": False,
            "evaluation_mutates_calibration": False,
        }

    @classmethod
    def _normalize_evidence(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every physical evidence item must be an object")
        evidence_id = cls._clean(raw.get("evidence_id"), 300)
        horizon_kind = cls._clean(raw.get("horizon_kind"), 40).lower()
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        source_identity = cls._clean(raw.get("source_identity"), 300)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        boundary_class = cls._clean(raw.get("boundary_class"), 80).upper()
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(ERROR + ": horizon_kind must be current or historical")
        if boundary_class not in BOUNDARY_CLASSES:
            raise ValueError(
                ERROR
                + ": boundary_class must be one of "
                + ",".join(BOUNDARY_CLASSES)
            )
        if not all((evidence_id, source_ref, source_tier, source_identity)):
            raise ValueError(
                ERROR
                + ": evidence_id, horizon_kind, boundary_class, source_ref, "
                + "source_tier, and source_identity are required"
            )
        physical_present = (
            "physical_enactment" in raw
            and raw.get("physical_enactment") is not None
        )
        physical_enactment = (
            raw.get("physical_enactment") if physical_present else None
        )
        if physical_present:
            _json(physical_enactment)
        item = {
            "evidence_id": evidence_id,
            "horizon_kind": horizon_kind,
            "observed_at": observed_at or None,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "boundary_class": boundary_class,
            "boundary_blocks_downstream": (
                boundary_class in BLOCKING_BOUNDARY_CLASSES
            ),
            "physical_present": bool(physical_present),
            "physical_enactment": physical_enactment,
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
            raise ValueError(ERROR + ": physical_evidence must be a list")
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
            value = item["physical_enactment"]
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
        explicit = [item for item in target if item["physical_present"]]
        selected = explicit[-1] if explicit else None
        latest_context = target[-1] if target else None
        values = cls._distinct(explicit)
        boundary_class = (
            selected["boundary_class"]
            if selected is not None
            else (
                latest_context["boundary_class"]
                if latest_context is not None
                else "UNKNOWN"
            )
        )
        boundary_blocks = boundary_class in BLOCKING_BOUNDARY_CLASSES
        return {
            "target_evidence": target,
            "explicit_physical_evidence": explicit,
            "selected_evidence": selected,
            "physical_enactment": (
                selected["physical_enactment"]
                if selected is not None
                else None
            ),
            "boundary_class": boundary_class,
            "boundary_blocks_downstream": boundary_blocks,
            "explicit_physical_values": values,
            "physical_contradiction_present": len(values) > 1,
        }

    @staticmethod
    def _result(projected: dict[str, Any]) -> tuple[str, str]:
        if not projected["target_evidence"]:
            return "UNKNOWN_NO_PHYSICAL_EVIDENCE", "UNKNOWN_NO_DATA"
        if not projected["explicit_physical_evidence"]:
            return "UNKNOWN_NO_EXPLICIT_PHYSICAL_ENACTMENT", "UNKNOWN_NO_DATA"
        if projected["boundary_class"] == "HARD_CLOSED":
            return "PHYSICAL_ENACTMENT_RESOLVED_HARD_BOUNDARY", "STATE_RESOLVED"
        if projected["boundary_blocks_downstream"]:
            return "PHYSICAL_ENACTMENT_RESOLVED_BOUNDARY_BLOCKED", "STATE_RESOLVED"
        return "PHYSICAL_ENACTMENT_CHANNEL_RESOLVED", "STATE_RESOLVED"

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
            "semantic": "Physical enactment channel E_R_phys",
            "channel": CHANNEL,
            "horizon_kind": horizon_kind,
            "physical_enactment": projected["physical_enactment"],
            "boundary_class": projected["boundary_class"],
            "boundary_blocks_downstream": projected[
                "boundary_blocks_downstream"
            ],
            "selected_evidence_id": (
                selected["evidence_id"] if selected is not None else None
            ),
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_physical_count": len(
                projected["explicit_physical_evidence"]
            ),
            "explicit_physical_values": projected[
                "explicit_physical_values"
            ],
            "physical_contradiction_present": projected[
                "physical_contradiction_present"
            ],
            "physical_rule": "latest_explicit_same_horizon",
            "physical_enactment_infers_consent": False,
            "consent_infers_physical_enactment": False,
            "open_route_infers_open_escalation": False,
            "one_tolerated_instance_infers_blanket_permission": False,
            "general_preference_infers_dyadic_consent": False,
            "hard_closed_boundary_overridden": False,
            "conditional_boundary_overridden": False,
            "actor_romantic_enactment_infers_physical_enactment": False,
            "selection_infers_physical_enactment": False,
            "generic_enactment_infers_physical_enactment": False,
            "relationship_channel_projected": False,
            "missing_physical_enactment_interpreted_as_zero_or_negative": False,
            "contradictions_collapsed": False,
            "historical_physical_enactment_promoted_to_current": False,
            "boundary_state_rewritten": False,
            "consent_rewritten": False,
            "actor_romantic_enactment_rewritten": False,
            "relationship_enactment_rewritten": False,
            "relationship_state_rewritten": False,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["physical_evidence"] = json.loads(
            item.pop("physical_evidence_json")
        )
        item["physical_enactment"] = json.loads(
            item.pop("physical_enactment_json")
        )
        item["boundary_blocks_downstream"] = bool(
            item["boundary_blocks_downstream"]
        )
        item["physical_contradiction_present"] = bool(
            item["physical_contradiction_present"]
        )
        item["explicit_physical_values"] = json.loads(
            item.pop("explicit_physical_values_json")
        )
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["channel"] = CHANNEL
        item["owner"] = "RelationshipState/EnactmentModel"
        item["boundary_state_mutated"] = False
        item["consent_mutated"] = False
        item["actor_romantic_enactment_mutated"] = False
        item["relationship_enactment_mutated"] = False
        item["relationship_state_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        horizon_kind: str,
        physical_evidence: list[dict[str, Any]] | None = None,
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
        evidence = self._normalize_evidence_set(physical_evidence)
        projected = self._project(evidence, horizon_kind=horizon_kind)
        selected = projected["selected_evidence"]
        selected_id = selected["evidence_id"] if selected is not None else None
        result_state, status = self._result(projected)
        source_manifest = {
            "physical_evidence": evidence,
            "target_evidence": projected["target_evidence"],
            "explicit_physical_evidence": projected[
                "explicit_physical_evidence"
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
                "physical_evidence": evidence,
                "physical_enactment": projected["physical_enactment"],
                "boundary_class": projected["boundary_class"],
                "boundary_blocks_downstream": projected[
                    "boundary_blocks_downstream"
                ],
                "selected_evidence_id": selected_id,
                "target_evidence_count": len(projected["target_evidence"]),
                "explicit_physical_count": len(
                    projected["explicit_physical_evidence"]
                ),
                "physical_contradiction_present": projected[
                    "physical_contradiction_present"
                ],
                "explicit_physical_values": projected[
                    "explicit_physical_values"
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
                SELECT * FROM physical_enactment_channel_evaluations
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

        evaluation_id = "rel-physical-enactment-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO physical_enactment_channel_evaluations(
                    evaluation_id,relation_id,horizon_kind,
                    physical_evidence_json,physical_enactment_json,
                    boundary_class,boundary_blocks_downstream,
                    selected_evidence_id,target_evidence_count,
                    explicit_physical_count,physical_contradiction_present,
                    explicit_physical_values_json,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    horizon_kind,
                    _json(evidence),
                    _json(projected["physical_enactment"]),
                    projected["boundary_class"],
                    int(projected["boundary_blocks_downstream"]),
                    selected_id,
                    len(projected["target_evidence"]),
                    len(projected["explicit_physical_evidence"]),
                    int(projected["physical_contradiction_present"]),
                    _json(projected["explicit_physical_values"]),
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
                SELECT * FROM physical_enactment_channel_evaluations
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
                SELECT * FROM physical_enactment_channel_evaluations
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
                SELECT * FROM physical_enactment_channel_evaluations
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
        evidence = source.get("physical_evidence")
        if not isinstance(evidence, list):
            errors.append("physical_evidence_manifest_not_list")
            evidence = []
        try:
            expected_evidence = self._normalize_evidence_set(evidence)
        except ValueError:
            expected_evidence = []
            errors.append("physical_evidence_normalization_failed")
        if item["physical_evidence"] != expected_evidence:
            errors.append("physical_evidence_mismatch")
        projected = self._project(
            expected_evidence,
            horizon_kind=item["horizon_kind"],
        )
        selected = projected["selected_evidence"]
        selected_id = selected["evidence_id"] if selected is not None else None
        expected_result, expected_status = self._result(projected)
        comparisons = {
            "physical_enactment": projected["physical_enactment"],
            "boundary_class": projected["boundary_class"],
            "boundary_blocks_downstream": projected[
                "boundary_blocks_downstream"
            ],
            "selected_evidence_id": selected_id,
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_physical_count": len(
                projected["explicit_physical_evidence"]
            ),
            "physical_contradiction_present": projected[
                "physical_contradiction_present"
            ],
            "explicit_physical_values": projected[
                "explicit_physical_values"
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
            "physical_evidence": expected_evidence,
            "target_evidence": projected["target_evidence"],
            "explicit_physical_evidence": projected[
                "explicit_physical_evidence"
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
                "physical_evidence": item["physical_evidence"],
                "physical_enactment": item["physical_enactment"],
                "boundary_class": item["boundary_class"],
                "boundary_blocks_downstream": item[
                    "boundary_blocks_downstream"
                ],
                "selected_evidence_id": item["selected_evidence_id"],
                "target_evidence_count": item["target_evidence_count"],
                "explicit_physical_count": item["explicit_physical_count"],
                "physical_contradiction_present": item[
                    "physical_contradiction_present"
                ],
                "explicit_physical_values": item[
                    "explicit_physical_values"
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
            "boundary_state_mutated": False,
            "consent_mutated": False,
            "actor_romantic_enactment_mutated": False,
            "relationship_enactment_mutated": False,
            "relationship_state_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "BLOCKING_BOUNDARY_CLASSES",
    "BOUNDARY_CLASSES",
    "CHANNEL",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "PhysicalEnactmentChannelEngine",
]
