"""CAP-117 Selection orthogonality projection.

Selection is a source-grounded axis that remains orthogonal to InspectableDepth,
StateValence, and Enactment. Deep telemetry, observed morphology, positive
valence, relationship title, or enactment cannot manufacture Selection or
FormalSelection.

CAP-105 and CAP-106 remain the native coordinate authorities for
BehavioralSelection and FormalSelection. This engine preserves explicit
source-native selection evidence without rewriting those coordinate stores.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from services.ingest.msc_source_tier import (require_no_selected_depth_frontier,
    require_no_personal_c_to_d_stage,
    require_no_personal_c1_partner_viability,
    require_no_personal_c2_emerging_behavioral_selection,
    require_no_personal_c3_durable_behavioral_selection,
    require_no_personal_c4_unofficial_bilateral_partner_role_frontier,
    require_no_personal_d_durable_enacted_partnership_stage)


SCHEMA = "MSC-SELECTION-ORTHOGONALITY-1.0"
ERROR = "MSC-RC-SELECTION-ORTHOGONALITY-001"
PRIMARY_AUTHORITY_LAW = "AUTH-024"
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


class SelectionOrthogonalityEngine:
    """Project explicit source-native Selection without cross-axis inference."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS selection_orthogonality_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    domain_key TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    selection_evidence_json TEXT NOT NULL,
                    selection_json TEXT NOT NULL,
                    formal_selection_json TEXT NOT NULL,
                    selected_selection_evidence_id TEXT,
                    selected_formal_selection_evidence_id TEXT,
                    target_evidence_count INTEGER NOT NULL,
                    explicit_selection_count INTEGER NOT NULL,
                    explicit_formal_selection_count INTEGER NOT NULL,
                    selection_contradiction_present INTEGER NOT NULL,
                    formal_selection_contradiction_present INTEGER NOT NULL,
                    explicit_selection_values_json TEXT NOT NULL,
                    explicit_formal_selection_values_json TEXT NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_selection_orthogonality
                    ON selection_orthogonality_evaluations(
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
            "source_capability": "CAP-117",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "2026-09-17 Architecture Refinement Addendum",
            "source_packet": "deep telemetry",
            "source_semantic": "selection evidence",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/DepthModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "inspectable_depth_orthogonal_to_selection": True,
            "state_valence_orthogonal_to_selection": True,
            "selection_orthogonal_to_enactment": True,
            "deep_telemetry_equals_deep_selection": False,
            "observed_morphology_equals_formal_choice": False,
            "positive_valence_equals_selection": False,
            "behavioral_selection_promotes_formal_selection": False,
            "relationship_title_equals_selection": False,
            "enactment_equals_selection": False,
            "consent_equals_selection": False,
            "frontier_height_equals_selection": False,
            "vapor_density_equals_selection": False,
            "missing_selection_interpreted_as_zero_or_negative": False,
            "contradictions_collapsed": False,
            "historical_selection_promoted_to_current": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_inspectable_depth": False,
            "evaluation_mutates_state_valence": False,
            "evaluation_mutates_behavioral_selection": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_frontier": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "transaction_149_enactment_orthogonality_implemented_here": False,
        }

    @classmethod
    def _normalize_evidence(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every selection evidence item must be an object")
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
        selection_present = "selection" in raw and raw.get("selection") is not None
        formal_present = (
            "formal_selection" in raw and raw.get("formal_selection") is not None
        )
        selection = raw.get("selection") if selection_present else None
        formal_selection = raw.get("formal_selection") if formal_present else None
        if selection_present:
            _json(selection)
        if formal_present:
            _json(formal_selection)
        item = {
            "evidence_id": evidence_id,
            "domain_key": domain_key,
            "horizon_kind": horizon_kind,
            "observed_at": observed_at or None,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "selection_present": bool(selection_present),
            "selection": selection,
            "formal_selection_present": bool(formal_present),
            "formal_selection": formal_selection,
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
            raise ValueError(ERROR + ": selection_evidence must be a list")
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
    def _distinct(items: list[dict[str, Any]], key: str) -> list[Any]:
        values: list[Any] = []
        seen: set[str] = set()
        for item in items:
            value = item[key]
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
        explicit_selection = [item for item in target if item["selection_present"]]
        explicit_formal = [
            item for item in target if item["formal_selection_present"]
        ]
        selected_selection = explicit_selection[-1] if explicit_selection else None
        selected_formal = explicit_formal[-1] if explicit_formal else None
        selection_values = cls._distinct(explicit_selection, "selection")
        formal_values = cls._distinct(explicit_formal, "formal_selection")
        return {
            "target_evidence": target,
            "explicit_selection_evidence": explicit_selection,
            "explicit_formal_selection_evidence": explicit_formal,
            "selected_selection_evidence": selected_selection,
            "selected_formal_selection_evidence": selected_formal,
            "selection": (
                selected_selection["selection"]
                if selected_selection is not None
                else None
            ),
            "formal_selection": (
                selected_formal["formal_selection"]
                if selected_formal is not None
                else None
            ),
            "explicit_selection_values": selection_values,
            "explicit_formal_selection_values": formal_values,
            "selection_contradiction_present": len(selection_values) > 1,
            "formal_selection_contradiction_present": len(formal_values) > 1,
        }

    @staticmethod
    def _result(projected: dict[str, Any]) -> tuple[str, str]:
        if not projected["target_evidence"]:
            return "UNKNOWN_NO_SELECTION_EVIDENCE", "UNKNOWN_NO_DATA"
        if (
            not projected["explicit_selection_evidence"]
            and not projected["explicit_formal_selection_evidence"]
        ):
            return "UNKNOWN_NO_EXPLICIT_SELECTION", "UNKNOWN_NO_DATA"
        return "SELECTION_ORTHOGONALITY_RESOLVED", "STATE_RESOLVED"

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
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["selection_evidence"] = json.loads(
            item.pop("selection_evidence_json")
        )
        item["selection"] = json.loads(item.pop("selection_json"))
        item["formal_selection"] = json.loads(
            item.pop("formal_selection_json")
        )
        item["selection_contradiction_present"] = bool(
            item["selection_contradiction_present"]
        )
        item["formal_selection_contradiction_present"] = bool(
            item["formal_selection_contradiction_present"]
        )
        item["explicit_selection_values"] = json.loads(
            item.pop("explicit_selection_values_json")
        )
        item["explicit_formal_selection_values"] = json.loads(
            item.pop("explicit_formal_selection_values_json")
        )
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/DepthModel"
        item["relationship_state_mutated"] = False
        item["behavioral_selection_mutated"] = False
        item["formal_selection_mutated"] = False
        item["enactment_mutated"] = False
        item["consent_mutated"] = False
        return item

    @staticmethod
    def _projection_manifest(
        projected: dict[str, Any],
        *,
        domain_key: str,
        horizon_kind: str,
    ) -> dict[str, Any]:
        selected_selection = projected["selected_selection_evidence"]
        selected_formal = projected["selected_formal_selection_evidence"]
        return {
            "semantic": "Selection orthogonality",
            "domain_key": domain_key,
            "horizon_kind": horizon_kind,
            "selection": projected["selection"],
            "formal_selection": projected["formal_selection"],
            "selected_selection_evidence_id": (
                selected_selection["evidence_id"]
                if selected_selection is not None
                else None
            ),
            "selected_formal_selection_evidence_id": (
                selected_formal["evidence_id"]
                if selected_formal is not None
                else None
            ),
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_selection_count": len(
                projected["explicit_selection_evidence"]
            ),
            "explicit_formal_selection_count": len(
                projected["explicit_formal_selection_evidence"]
            ),
            "explicit_selection_values": projected["explicit_selection_values"],
            "explicit_formal_selection_values": projected[
                "explicit_formal_selection_values"
            ],
            "selection_contradiction_present": projected[
                "selection_contradiction_present"
            ],
            "formal_selection_contradiction_present": projected[
                "formal_selection_contradiction_present"
            ],
            "selection_rule": "latest_explicit_same_domain_same_horizon",
            "formal_selection_rule": "latest_explicit_same_domain_same_horizon",
            "inspectable_depth_infers_selection": False,
            "state_valence_infers_selection": False,
            "deep_telemetry_infers_selection": False,
            "observed_morphology_infers_formal_selection": False,
            "behavioral_selection_infers_formal_selection": False,
            "enactment_infers_selection": False,
            "consent_infers_selection": False,
            "relationship_title_infers_selection": False,
            "frontier_height_infers_selection": False,
            "vapor_density_infers_selection": False,
            "missing_selection_interpreted_as_zero_or_negative": False,
            "contradictions_collapsed": False,
            "historical_selection_promoted_to_current": False,
            "inspectable_depth_rewritten": False,
            "state_valence_rewritten": False,
            "behavioral_selection_rewritten": False,
            "formal_selection_rewritten": False,
            "enactment_rewritten": False,
            "frontier_rewritten": False,
            "gate_state_rewritten": False,
            "relationship_state_rewritten": False,
        }

    def evaluate(
        self,
        *,
        relation_id: str,
        domain_key: str,
        horizon_kind: str,
        selection_evidence: list[dict[str, Any]] | None = None,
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
        require_no_personal_d_durable_enacted_partnership_stage(domain_key)
        require_no_personal_c4_unofficial_bilateral_partner_role_frontier(domain_key)
        require_no_personal_c3_durable_behavioral_selection(domain_key)
        require_no_personal_c2_emerging_behavioral_selection(domain_key)
        require_no_personal_c1_partner_viability(domain_key)
        require_no_personal_c_to_d_stage(domain_key)
        require_no_selected_depth_frontier(domain_key)
        if isinstance(selection_evidence, list):
            for raw in selection_evidence:
                require_no_personal_d_durable_enacted_partnership_stage(provenance=raw)
                require_no_personal_c4_unofficial_bilateral_partner_role_frontier(provenance=raw)
                require_no_personal_c3_durable_behavioral_selection(provenance=raw)
                require_no_personal_c2_emerging_behavioral_selection(provenance=raw)
                require_no_personal_c1_partner_viability(provenance=raw)
                require_no_personal_c_to_d_stage(provenance=raw)
                require_no_selected_depth_frontier(provenance=raw)
        self.store.get_relation(relation_id)
        evidence = self._normalize_evidence_set(selection_evidence)
        projected = self._project(
            evidence,
            domain_key=domain_key,
            horizon_kind=horizon_kind,
        )
        selected_selection = projected["selected_selection_evidence"]
        selected_formal = projected["selected_formal_selection_evidence"]
        selected_selection_id = (
            selected_selection["evidence_id"]
            if selected_selection is not None
            else None
        )
        selected_formal_id = (
            selected_formal["evidence_id"]
            if selected_formal is not None
            else None
        )
        result_state, status = self._result(projected)
        projection = self._projection_manifest(
            projected,
            domain_key=domain_key,
            horizon_kind=horizon_kind,
        )
        source_manifest = {
            "selection_evidence": evidence,
            "target_evidence": projected["target_evidence"],
            "explicit_selection_evidence": projected[
                "explicit_selection_evidence"
            ],
            "explicit_formal_selection_evidence": projected[
                "explicit_formal_selection_evidence"
            ],
            "selected_selection_evidence": selected_selection,
            "selected_formal_selection_evidence": selected_formal,
            "projection": projection,
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            {
                "relation_id": relation_id,
                "domain_key": domain_key,
                "horizon_kind": horizon_kind,
                "selection_evidence": evidence,
                "selection": projected["selection"],
                "formal_selection": projected["formal_selection"],
                "selected_selection_evidence_id": selected_selection_id,
                "selected_formal_selection_evidence_id": selected_formal_id,
                "target_evidence_count": len(projected["target_evidence"]),
                "explicit_selection_count": len(
                    projected["explicit_selection_evidence"]
                ),
                "explicit_formal_selection_count": len(
                    projected["explicit_formal_selection_evidence"]
                ),
                "selection_contradiction_present": projected[
                    "selection_contradiction_present"
                ],
                "formal_selection_contradiction_present": projected[
                    "formal_selection_contradiction_present"
                ],
                "explicit_selection_values": projected[
                    "explicit_selection_values"
                ],
                "explicit_formal_selection_values": projected[
                    "explicit_formal_selection_values"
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
                SELECT * FROM selection_orthogonality_evaluations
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

        evaluation_id = "rel-selection-orthogonality-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO selection_orthogonality_evaluations(
                    evaluation_id,relation_id,domain_key,horizon_kind,
                    selection_evidence_json,selection_json,formal_selection_json,
                    selected_selection_evidence_id,
                    selected_formal_selection_evidence_id,
                    target_evidence_count,explicit_selection_count,
                    explicit_formal_selection_count,
                    selection_contradiction_present,
                    formal_selection_contradiction_present,
                    explicit_selection_values_json,
                    explicit_formal_selection_values_json,
                    result_state,status,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    domain_key,
                    horizon_kind,
                    _json(evidence),
                    _json(projected["selection"]),
                    _json(projected["formal_selection"]),
                    selected_selection_id,
                    selected_formal_id,
                    len(projected["target_evidence"]),
                    len(projected["explicit_selection_evidence"]),
                    len(projected["explicit_formal_selection_evidence"]),
                    int(projected["selection_contradiction_present"]),
                    int(projected["formal_selection_contradiction_present"]),
                    _json(projected["explicit_selection_values"]),
                    _json(projected["explicit_formal_selection_values"]),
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
                SELECT * FROM selection_orthogonality_evaluations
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
                SELECT * FROM selection_orthogonality_evaluations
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
                SELECT * FROM selection_orthogonality_evaluations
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
        evidence = source.get("selection_evidence")
        projection = source.get("projection")
        if not isinstance(evidence, list):
            errors.append("selection_evidence_manifest_not_list")
            evidence = []
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object")
            projection = {}

        try:
            expected_evidence = self._normalize_evidence_set(evidence)
        except ValueError:
            expected_evidence = []
            errors.append("selection_evidence_normalization_failed")
        if item["selection_evidence"] != expected_evidence:
            errors.append("selection_evidence_mismatch")

        projected = self._project(
            expected_evidence,
            domain_key=item["domain_key"],
            horizon_kind=item["horizon_kind"],
        )
        selected_selection = projected["selected_selection_evidence"]
        selected_formal = projected["selected_formal_selection_evidence"]
        selected_selection_id = (
            selected_selection["evidence_id"]
            if selected_selection is not None
            else None
        )
        selected_formal_id = (
            selected_formal["evidence_id"]
            if selected_formal is not None
            else None
        )
        expected_result, expected_status = self._result(projected)

        comparisons = {
            "selection": projected["selection"],
            "formal_selection": projected["formal_selection"],
            "selected_selection_evidence_id": selected_selection_id,
            "selected_formal_selection_evidence_id": selected_formal_id,
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_selection_count": len(
                projected["explicit_selection_evidence"]
            ),
            "explicit_formal_selection_count": len(
                projected["explicit_formal_selection_evidence"]
            ),
            "selection_contradiction_present": projected[
                "selection_contradiction_present"
            ],
            "formal_selection_contradiction_present": projected[
                "formal_selection_contradiction_present"
            ],
            "explicit_selection_values": projected[
                "explicit_selection_values"
            ],
            "explicit_formal_selection_values": projected[
                "explicit_formal_selection_values"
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
            "selection_evidence": expected_evidence,
            "target_evidence": projected["target_evidence"],
            "explicit_selection_evidence": projected[
                "explicit_selection_evidence"
            ],
            "explicit_formal_selection_evidence": projected[
                "explicit_formal_selection_evidence"
            ],
            "selected_selection_evidence": selected_selection,
            "selected_formal_selection_evidence": selected_formal,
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
                "selection_evidence": item["selection_evidence"],
                "selection": item["selection"],
                "formal_selection": item["formal_selection"],
                "selected_selection_evidence_id": item[
                    "selected_selection_evidence_id"
                ],
                "selected_formal_selection_evidence_id": item[
                    "selected_formal_selection_evidence_id"
                ],
                "target_evidence_count": item["target_evidence_count"],
                "explicit_selection_count": item["explicit_selection_count"],
                "explicit_formal_selection_count": item[
                    "explicit_formal_selection_count"
                ],
                "selection_contradiction_present": item[
                    "selection_contradiction_present"
                ],
                "formal_selection_contradiction_present": item[
                    "formal_selection_contradiction_present"
                ],
                "explicit_selection_values": item["explicit_selection_values"],
                "explicit_formal_selection_values": item[
                    "explicit_formal_selection_values"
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
            "behavioral_selection_mutated": False,
            "formal_selection_mutated": False,
            "enactment_mutated": False,
            "consent_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "SelectionOrthogonalityEngine",
]
