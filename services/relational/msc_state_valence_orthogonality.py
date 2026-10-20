"""CAP-116 StateValence orthogonality projection.

StateValence is an explicit source-grounded state axis that remains orthogonal
to InspectableDepth, Selection, and Enactment. Deep/high-volume telemetry may
coexist with weak, mixed, or negative valence.

The source does not define a universal numeric valence scale, so this engine
preserves explicit source-native valence values and contradiction history. It
does not infer valence from diagnostic depth, information volume, reciprocity,
Selection, enactment, consent, or frontier state.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-STATE-VALENCE-ORTHOGONALITY-1.0"
ERROR = "MSC-RC-STATE-VALENCE-ORTHOGONALITY-001"
PRIMARY_AUTHORITY_LAW = "AUTH-006"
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


class StateValenceOrthogonalityEngine:
    """Project explicit source-native StateValence without cross-axis inference."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS state_valence_orthogonality_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    domain_key TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    valence_evidence_json TEXT NOT NULL,
                    state_valence_json TEXT NOT NULL,
                    selected_evidence_id TEXT,
                    target_evidence_count INTEGER NOT NULL,
                    explicit_valence_count INTEGER NOT NULL,
                    contradiction_present INTEGER NOT NULL,
                    explicit_valence_values_json TEXT NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_state_valence_orthogonality
                    ON state_valence_orthogonality_evaluations(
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
            "source_capability": "CAP-116",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "2026-09-17 Architecture Refinement Addendum",
            "source_packet": "deep telemetry",
            "source_semantic": "valence evidence",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/DepthModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "inspectable_depth_orthogonal_to_state_valence": True,
            "state_valence_orthogonal_to_selection": True,
            "state_valence_orthogonal_to_enactment": True,
            "high_information_volume_equals_high_positive_state": False,
            "deep_telemetry_equals_positive_state": False,
            "high_reciprocal_engagement_equals_positive_state": False,
            "selection_equals_positive_state": False,
            "enactment_equals_positive_state": False,
            "consent_equals_positive_state": False,
            "frontier_height_equals_positive_state": False,
            "universal_numeric_valence_scale_invented_here": False,
            "contradictions_collapsed": False,
            "missing_valence_interpreted_as_neutral": False,
            "historical_valence_promoted_to_current": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_inspectable_depth": False,
            "evaluation_mutates_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_frontier": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "transaction_148_selection_orthogonality_implemented_here": False,
            "transaction_149_enactment_orthogonality_implemented_here": False,
        }

    @classmethod
    def _normalize_evidence(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every valence evidence item must be an object")
        evidence_id = cls._clean(raw.get("evidence_id"), 300)
        domain_key = cls._clean(raw.get("domain_key"), 160)
        horizon_kind = cls._clean(raw.get("horizon_kind"), 40).lower()
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        source_identity = cls._clean(raw.get("source_identity"), 300)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(ERROR + ": horizon_kind must be current or historical")
        if not all(
            (
                evidence_id,
                domain_key,
                source_ref,
                source_tier,
                source_identity,
            )
        ):
            raise ValueError(
                ERROR
                + ": evidence_id, domain_key, horizon_kind, source_ref, "
                + "source_tier, and source_identity are required"
            )
        valence_present = "state_valence" in raw and raw.get("state_valence") is not None
        state_valence = raw.get("state_valence") if valence_present else None
        if valence_present:
            _json(state_valence)
        item = {
            "evidence_id": evidence_id,
            "domain_key": domain_key,
            "horizon_kind": horizon_kind,
            "observed_at": observed_at or None,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "state_valence_present": bool(valence_present),
            "state_valence": state_valence,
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
            raise ValueError(ERROR + ": valence_evidence must be a list")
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
    def _project(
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
        explicit = [
            item
            for item in target
            if item["state_valence_present"]
        ]
        selected = explicit[-1] if explicit else None

        unique_values: list[Any] = []
        serialized_seen: set[str] = set()
        for item in explicit:
            serialized = _json(item["state_valence"])
            if serialized not in serialized_seen:
                serialized_seen.add(serialized)
                unique_values.append(item["state_valence"])

        return {
            "target_evidence": target,
            "explicit_valence_evidence": explicit,
            "selected_evidence": selected,
            "state_valence": (
                selected["state_valence"] if selected is not None else None
            ),
            "explicit_valence_values": unique_values,
            "contradiction_present": len(unique_values) > 1,
        }

    @staticmethod
    def _result(projected: dict[str, Any]) -> tuple[str, str]:
        if not projected["target_evidence"]:
            return "UNKNOWN_NO_VALENCE_EVIDENCE", "UNKNOWN_NO_DATA"
        if not projected["explicit_valence_evidence"]:
            return "UNKNOWN_NO_EXPLICIT_STATE_VALENCE", "UNKNOWN_NO_DATA"
        return "STATE_VALENCE_ORTHOGONALITY_RESOLVED", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(payload: dict[str, Any]) -> str:
        return hashlib.sha256(_json(payload).encode("utf-8")).hexdigest()

    @staticmethod
    def _fingerprint(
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
        item["valence_evidence"] = json.loads(
            item.pop("valence_evidence_json")
        )
        item["state_valence"] = json.loads(
            item.pop("state_valence_json")
        )
        item["contradiction_present"] = bool(
            item["contradiction_present"]
        )
        item["explicit_valence_values"] = json.loads(
            item.pop("explicit_valence_values_json")
        )
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/DepthModel"
        item["relationship_state_mutated"] = False
        item["selection_mutated"] = False
        item["enactment_mutated"] = False
        item["consent_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        domain_key: str,
        horizon_kind: str,
        valence_evidence: list[dict[str, Any]] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        domain_key = self._clean(domain_key, 160)
        horizon_kind = self._clean(horizon_kind, 40).lower()
        if not relation_id or not domain_key:
            raise ValueError(
                ERROR + ": relation_id and domain_key are required"
            )
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(
                ERROR + ": horizon_kind must be current or historical"
            )
        self.store.get_relation(relation_id)
        evidence = self._normalize_evidence_set(valence_evidence)
        projected = self._project(
            evidence,
            domain_key=domain_key,
            horizon_kind=horizon_kind,
        )
        selected = projected["selected_evidence"]
        selected_evidence_id = (
            selected["evidence_id"] if selected is not None else None
        )
        result_state, status = self._result(projected)

        source_manifest = {
            "valence_evidence": evidence,
            "target_evidence": projected["target_evidence"],
            "explicit_valence_evidence": projected[
                "explicit_valence_evidence"
            ],
            "selected_evidence": selected,
            "projection": {
                "semantic": "StateValence orthogonality",
                "domain_key": domain_key,
                "horizon_kind": horizon_kind,
                "state_valence": projected["state_valence"],
                "selected_evidence_id": selected_evidence_id,
                "target_evidence_count": len(projected["target_evidence"]),
                "explicit_valence_count": len(
                    projected["explicit_valence_evidence"]
                ),
                "explicit_valence_values": projected[
                    "explicit_valence_values"
                ],
                "contradiction_present": projected[
                    "contradiction_present"
                ],
                "valence_selection_rule": "latest_explicit_same_domain_same_horizon",
                "inspectable_depth_infers_valence": False,
                "information_volume_infers_positive_valence": False,
                "deep_telemetry_infers_positive_valence": False,
                "reciprocal_engagement_infers_positive_valence": False,
                "selection_infers_positive_valence": False,
                "formal_selection_infers_positive_valence": False,
                "enactment_infers_positive_valence": False,
                "consent_infers_positive_valence": False,
                "frontier_height_infers_positive_valence": False,
                "vapor_density_infers_positive_valence": False,
                "contradictions_collapsed": False,
                "missing_valence_interpreted_as_neutral": False,
                "historical_valence_promoted_to_current": False,
                "inspectable_depth_rewritten": False,
                "selection_rewritten": False,
                "enactment_rewritten": False,
                "frontier_rewritten": False,
                "gate_state_rewritten": False,
                "relationship_state_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            {
                "relation_id": relation_id,
                "domain_key": domain_key,
                "horizon_kind": horizon_kind,
                "valence_evidence": evidence,
                "state_valence": projected["state_valence"],
                "selected_evidence_id": selected_evidence_id,
                "target_evidence_count": len(projected["target_evidence"]),
                "explicit_valence_count": len(
                    projected["explicit_valence_evidence"]
                ),
                "contradiction_present": projected[
                    "contradiction_present"
                ],
                "explicit_valence_values": projected[
                    "explicit_valence_values"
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
                SELECT * FROM state_valence_orthogonality_evaluations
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

        evaluation_id = "rel-state-valence-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO state_valence_orthogonality_evaluations(
                    evaluation_id,relation_id,domain_key,horizon_kind,
                    valence_evidence_json,state_valence_json,
                    selected_evidence_id,target_evidence_count,
                    explicit_valence_count,contradiction_present,
                    explicit_valence_values_json,result_state,status,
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
                    _json(projected["state_valence"]),
                    selected_evidence_id,
                    len(projected["target_evidence"]),
                    len(projected["explicit_valence_evidence"]),
                    int(projected["contradiction_present"]),
                    _json(projected["explicit_valence_values"]),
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
                SELECT * FROM state_valence_orthogonality_evaluations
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
                SELECT * FROM state_valence_orthogonality_evaluations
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
                SELECT * FROM state_valence_orthogonality_evaluations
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
        evidence = source.get("valence_evidence")
        projection = source.get("projection")
        if not isinstance(evidence, list):
            errors.append("valence_evidence_manifest_not_list")
            evidence = []
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object")
            projection = {}

        try:
            expected_evidence = self._normalize_evidence_set(evidence)
        except ValueError:
            expected_evidence = []
            errors.append("valence_evidence_normalization_failed")
        if item["valence_evidence"] != expected_evidence:
            errors.append("valence_evidence_mismatch")

        projected = self._project(
            expected_evidence,
            domain_key=item["domain_key"],
            horizon_kind=item["horizon_kind"],
        )
        selected = projected["selected_evidence"]
        selected_id = selected["evidence_id"] if selected is not None else None
        expected_result, expected_status = self._result(projected)

        comparisons = {
            "state_valence": projected["state_valence"],
            "selected_evidence_id": selected_id,
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_valence_count": len(
                projected["explicit_valence_evidence"]
            ),
            "contradiction_present": projected[
                "contradiction_present"
            ],
            "explicit_valence_values": projected[
                "explicit_valence_values"
            ],
        }
        for key, expected in comparisons.items():
            if item[key] != expected:
                errors.append(key + "_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if source.get("target_evidence") != projected["target_evidence"]:
            errors.append("target_evidence_mismatch")
        if source.get("explicit_valence_evidence") != projected[
            "explicit_valence_evidence"
        ]:
            errors.append("explicit_valence_evidence_mismatch")
        if source.get("selected_evidence") != selected:
            errors.append("selected_evidence_mismatch")

        expected_projection = {
            "semantic": "StateValence orthogonality",
            "domain_key": item["domain_key"],
            "horizon_kind": item["horizon_kind"],
            "state_valence": projected["state_valence"],
            "selected_evidence_id": selected_id,
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_valence_count": len(
                projected["explicit_valence_evidence"]
            ),
            "explicit_valence_values": projected[
                "explicit_valence_values"
            ],
            "contradiction_present": projected[
                "contradiction_present"
            ],
        }
        for key, expected in expected_projection.items():
            if projection.get(key) != expected:
                errors.append(key + "_projection_mismatch")

        for key in (
            "inspectable_depth_infers_valence",
            "information_volume_infers_positive_valence",
            "deep_telemetry_infers_positive_valence",
            "reciprocal_engagement_infers_positive_valence",
            "selection_infers_positive_valence",
            "formal_selection_infers_positive_valence",
            "enactment_infers_positive_valence",
            "consent_infers_positive_valence",
            "frontier_height_infers_positive_valence",
            "vapor_density_infers_positive_valence",
            "contradictions_collapsed",
            "missing_valence_interpreted_as_neutral",
            "historical_valence_promoted_to_current",
            "inspectable_depth_rewritten",
            "selection_rewritten",
            "enactment_rewritten",
            "frontier_rewritten",
            "gate_state_rewritten",
            "relationship_state_rewritten",
        ):
            if projection.get(key) is not False:
                errors.append(key + "_claim")
        if (
            projection.get("valence_selection_rule")
            != "latest_explicit_same_domain_same_horizon"
        ):
            errors.append("valence_selection_rule_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            {
                "relation_id": item["relation_id"],
                "domain_key": item["domain_key"],
                "horizon_kind": item["horizon_kind"],
                "valence_evidence": item["valence_evidence"],
                "state_valence": item["state_valence"],
                "selected_evidence_id": item["selected_evidence_id"],
                "target_evidence_count": item["target_evidence_count"],
                "explicit_valence_count": item["explicit_valence_count"],
                "contradiction_present": item["contradiction_present"],
                "explicit_valence_values": item[
                    "explicit_valence_values"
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
            "enactment_mutated": False,
            "consent_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "StateValenceOrthogonalityEngine",
]
