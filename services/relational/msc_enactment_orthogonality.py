"""CAP-118 Enactment orthogonality projection.

Enactment is a source-grounded behavior axis that remains orthogonal to
InspectableDepth, StateValence, Selection, consent, relationship title, and
observed morphology. Selection or rich telemetry cannot manufacture enactment.

CAP-119 and later capabilities own actor/channel decomposition. This engine
preserves only explicit source-native enactment evidence and does not infer
E_R_Thor, E_R_Els, E_R_Mutual, E_R_phys, E_REL, or other actor/channel states.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from services.ingest.msc_source_tier import require_no_enacted_depth_frontier


SCHEMA = "MSC-ENACTMENT-ORTHOGONALITY-1.0"
ERROR = "MSC-RC-ENACTMENT-ORTHOGONALITY-001"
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


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class EnactmentOrthogonalityEngine:
    """Project explicit enactment without cross-axis or actor inference."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS enactment_orthogonality_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    domain_key TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    enactment_evidence_json TEXT NOT NULL,
                    enactment_json TEXT NOT NULL,
                    selected_evidence_id TEXT,
                    target_evidence_count INTEGER NOT NULL,
                    explicit_enactment_count INTEGER NOT NULL,
                    enactment_contradiction_present INTEGER NOT NULL,
                    explicit_enactment_values_json TEXT NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_enactment_orthogonality
                    ON enactment_orthogonality_evaluations(
                        relation_id,domain_key,horizon_kind,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-118",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "2026-09-17/23 Architecture Refinement addenda",
            "source_packet": "enactment evidence",
            "source_semantic": "enactment evidence",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/EnactmentModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "inspectable_depth_orthogonal_to_enactment": True,
            "state_valence_orthogonal_to_enactment": True,
            "selection_orthogonal_to_enactment": True,
            "behavioral_selection_equals_enactment": False,
            "formal_selection_equals_enactment": False,
            "deep_telemetry_equals_enactment": False,
            "observed_morphology_equals_enactment": False,
            "action_rung_alone_equals_enactment": False,
            "reciprocity_equals_enactment": False,
            "consent_equals_enactment": False,
            "relationship_title_equals_enactment": False,
            "frontier_height_equals_enactment": False,
            "vapor_density_equals_enactment": False,
            "mutual_enactment_inferred_from_unilateral_action": False,
            "missing_enactment_interpreted_as_zero_or_negative": False,
            "contradictions_collapsed": False,
            "historical_enactment_promoted_to_current": False,
            "actor_resolved_enactment_implemented_here": False,
            "physical_enactment_channel_implemented_here": False,
            "relationship_enactment_channel_implemented_here": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_inspectable_depth": False,
            "evaluation_mutates_state_valence": False,
            "evaluation_mutates_selection": False,
            "evaluation_mutates_enactment_channels": False,
            "evaluation_mutates_frontier": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
        }

    @classmethod
    def _normalize_evidence(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every enactment evidence item must be an object")
        evidence_id = cls._clean(raw.get("evidence_id"), 300)
        domain_key = cls._clean(raw.get("domain_key"), 160)
        horizon_kind = cls._clean(raw.get("horizon_kind"), 40).lower()
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        source_identity = cls._clean(raw.get("source_identity"), 300)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(ERROR + ": horizon_kind must be current or historical")
        if not all((evidence_id, domain_key, source_ref, source_tier, source_identity)):
            raise ValueError(
                ERROR
                + ": evidence_id, domain_key, horizon_kind, source_ref, "
                + "source_tier, and source_identity are required"
            )
        enactment_present = "enactment" in raw and raw.get("enactment") is not None
        enactment = raw.get("enactment") if enactment_present else None
        if enactment_present:
            _json(enactment)
        item = {
            "evidence_id": evidence_id,
            "domain_key": domain_key,
            "horizon_kind": horizon_kind,
            "observed_at": observed_at or None,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "enactment_present": bool(enactment_present),
            "enactment": enactment,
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
            raise ValueError(ERROR + ": enactment_evidence must be a list")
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
                item["domain_key"],
                item["horizon_kind"],
                item["evidence_id"],
            ),
        )

    @staticmethod
    def _distinct(items: list[dict[str, Any]]) -> list[Any]:
        values: list[Any] = []
        seen: set[str] = set()
        for item in items:
            value = item["enactment"]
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
        domain_key: str,
        horizon_kind: str,
    ) -> dict[str, Any]:
        target = [
            item
            for item in evidence
            if item["domain_key"] == domain_key
            and item["horizon_kind"] == horizon_kind
        ]
        explicit = [item for item in target if item["enactment_present"]]
        selected = explicit[-1] if explicit else None
        values = cls._distinct(explicit)
        return {
            "target_evidence": target,
            "explicit_enactment_evidence": explicit,
            "selected_evidence": selected,
            "enactment": selected["enactment"] if selected is not None else None,
            "explicit_enactment_values": values,
            "enactment_contradiction_present": len(values) > 1,
        }

    @staticmethod
    def _result(projected: dict[str, Any]) -> tuple[str, str]:
        if not projected["target_evidence"]:
            return "UNKNOWN_NO_ENACTMENT_EVIDENCE", "UNKNOWN_NO_DATA"
        if not projected["explicit_enactment_evidence"]:
            return "UNKNOWN_NO_EXPLICIT_ENACTMENT", "UNKNOWN_NO_DATA"
        return "ENACTMENT_ORTHOGONALITY_RESOLVED", "STATE_RESOLVED"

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
        domain_key: str,
        horizon_kind: str,
    ) -> dict[str, Any]:
        selected = projected["selected_evidence"]
        return {
            "semantic": "Enactment orthogonality",
            "domain_key": domain_key,
            "horizon_kind": horizon_kind,
            "enactment": projected["enactment"],
            "selected_evidence_id": (
                selected["evidence_id"] if selected is not None else None
            ),
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_enactment_count": len(
                projected["explicit_enactment_evidence"]
            ),
            "explicit_enactment_values": projected[
                "explicit_enactment_values"
            ],
            "enactment_contradiction_present": projected[
                "enactment_contradiction_present"
            ],
            "enactment_rule": "latest_explicit_same_domain_same_horizon",
            "inspectable_depth_infers_enactment": False,
            "state_valence_infers_enactment": False,
            "behavioral_selection_infers_enactment": False,
            "formal_selection_infers_enactment": False,
            "deep_telemetry_infers_enactment": False,
            "observed_morphology_infers_enactment": False,
            "action_rung_alone_infers_enactment": False,
            "reciprocity_infers_enactment": False,
            "consent_infers_enactment": False,
            "relationship_title_infers_enactment": False,
            "frontier_height_infers_enactment": False,
            "vapor_density_infers_enactment": False,
            "unilateral_action_infers_mutual_enactment": False,
            "actor_resolved_channels_projected": False,
            "physical_channel_projected": False,
            "relationship_channel_projected": False,
            "missing_enactment_interpreted_as_zero_or_negative": False,
            "contradictions_collapsed": False,
            "historical_enactment_promoted_to_current": False,
            "inspectable_depth_rewritten": False,
            "state_valence_rewritten": False,
            "selection_rewritten": False,
            "enactment_channels_rewritten": False,
            "frontier_rewritten": False,
            "gate_state_rewritten": False,
            "relationship_state_rewritten": False,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["enactment_evidence"] = json.loads(
            item.pop("enactment_evidence_json")
        )
        item["enactment"] = json.loads(item.pop("enactment_json"))
        item["enactment_contradiction_present"] = bool(
            item["enactment_contradiction_present"]
        )
        item["explicit_enactment_values"] = json.loads(
            item.pop("explicit_enactment_values_json")
        )
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/EnactmentModel"
        item["relationship_state_mutated"] = False
        item["selection_mutated"] = False
        item["enactment_channels_mutated"] = False
        item["consent_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        domain_key: str,
        horizon_kind: str,
        enactment_evidence: list[dict[str, Any]] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        domain_key = self._clean(domain_key, 160)
        horizon_kind = self._clean(horizon_kind, 40).lower()
        if not relation_id or not domain_key:
            raise ValueError(ERROR + ": relation_id and domain_key are required")
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(ERROR + ": horizon_kind must be current or historical")
        require_no_enacted_depth_frontier(domain_key)
        if isinstance(enactment_evidence, list):
            for raw in enactment_evidence:
                require_no_enacted_depth_frontier(provenance=raw)
        self.store.get_relation(relation_id)
        evidence = self._normalize_evidence_set(enactment_evidence)
        projected = self._project(
            evidence,
            domain_key=domain_key,
            horizon_kind=horizon_kind,
        )
        selected = projected["selected_evidence"]
        selected_id = selected["evidence_id"] if selected is not None else None
        result_state, status = self._result(projected)
        source_manifest = {
            "enactment_evidence": evidence,
            "target_evidence": projected["target_evidence"],
            "explicit_enactment_evidence": projected[
                "explicit_enactment_evidence"
            ],
            "selected_evidence": selected,
            "projection": self._projection_manifest(
                projected,
                domain_key=domain_key,
                horizon_kind=horizon_kind,
            ),
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            {
                "relation_id": relation_id,
                "domain_key": domain_key,
                "horizon_kind": horizon_kind,
                "enactment_evidence": evidence,
                "enactment": projected["enactment"],
                "selected_evidence_id": selected_id,
                "target_evidence_count": len(projected["target_evidence"]),
                "explicit_enactment_count": len(
                    projected["explicit_enactment_evidence"]
                ),
                "enactment_contradiction_present": projected[
                    "enactment_contradiction_present"
                ],
                "explicit_enactment_values": projected[
                    "explicit_enactment_values"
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
                SELECT * FROM enactment_orthogonality_evaluations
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

        evaluation_id = "rel-enactment-orthogonality-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO enactment_orthogonality_evaluations(
                    evaluation_id,relation_id,domain_key,horizon_kind,
                    enactment_evidence_json,enactment_json,
                    selected_evidence_id,target_evidence_count,
                    explicit_enactment_count,
                    enactment_contradiction_present,
                    explicit_enactment_values_json,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    domain_key,
                    horizon_kind,
                    _json(evidence),
                    _json(projected["enactment"]),
                    selected_id,
                    len(projected["target_evidence"]),
                    len(projected["explicit_enactment_evidence"]),
                    int(projected["enactment_contradiction_present"]),
                    _json(projected["explicit_enactment_values"]),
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
                SELECT * FROM enactment_orthogonality_evaluations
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
                SELECT * FROM enactment_orthogonality_evaluations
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
                SELECT * FROM enactment_orthogonality_evaluations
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
        evidence = source.get("enactment_evidence")
        if not isinstance(evidence, list):
            errors.append("enactment_evidence_manifest_not_list")
            evidence = []
        try:
            expected_evidence = self._normalize_evidence_set(evidence)
        except ValueError:
            expected_evidence = []
            errors.append("enactment_evidence_normalization_failed")
        if item["enactment_evidence"] != expected_evidence:
            errors.append("enactment_evidence_mismatch")

        projected = self._project(
            expected_evidence,
            domain_key=item["domain_key"],
            horizon_kind=item["horizon_kind"],
        )
        selected = projected["selected_evidence"]
        selected_id = selected["evidence_id"] if selected is not None else None
        expected_result, expected_status = self._result(projected)
        comparisons = {
            "enactment": projected["enactment"],
            "selected_evidence_id": selected_id,
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_enactment_count": len(
                projected["explicit_enactment_evidence"]
            ),
            "enactment_contradiction_present": projected[
                "enactment_contradiction_present"
            ],
            "explicit_enactment_values": projected[
                "explicit_enactment_values"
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
            "enactment_evidence": expected_evidence,
            "target_evidence": projected["target_evidence"],
            "explicit_enactment_evidence": projected[
                "explicit_enactment_evidence"
            ],
            "selected_evidence": selected,
            "projection": self._projection_manifest(
                projected,
                domain_key=item["domain_key"],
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
                "domain_key": item["domain_key"],
                "horizon_kind": item["horizon_kind"],
                "enactment_evidence": item["enactment_evidence"],
                "enactment": item["enactment"],
                "selected_evidence_id": item["selected_evidence_id"],
                "target_evidence_count": item["target_evidence_count"],
                "explicit_enactment_count": item["explicit_enactment_count"],
                "enactment_contradiction_present": item[
                    "enactment_contradiction_present"
                ],
                "explicit_enactment_values": item[
                    "explicit_enactment_values"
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
            "relationship_state_mutated": False,
            "selection_mutated": False,
            "enactment_channels_mutated": False,
            "consent_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "EnactmentOrthogonalityEngine",
]
