"""CAP-114 VaporField projection.

Vapor is detectable deeper traffic/telemetry without durable selection. The
canonical field is seven-dimensional:
Presence, Density, Persistence, Coherence, ReachDepth, Valence, SourceDiversity.

This engine preserves explicit source-grounded VaporField assessments over a
micro-evidence stack. It does not infer field dimensions from message count,
source count, depth, or a VAPOR_BURST label, and it never promotes Selection,
enactment, consent, or historical measurements.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-VAPOR-FIELD-1.0"
ERROR = "MSC-RC-VAPOR-FIELD-001"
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
DENSITY_STATES = {
    "TRACE",
    "LOW",
    "MODERATE",
    "HIGH",
    "SATURATED_DIAGNOSTIC",
}
PERSISTENCE_STATES = {
    "TRANSIENT",
    "EPISODIC",
    "REPEATED",
    "CROSS_DAY",
}
COHERENCE_STATES = {
    "SCATTERED",
    "DOMAIN_COHERENT",
    "MULTI_DOMAIN_COHERENT",
}
FIELD_KEYS = (
    "presence",
    "density",
    "persistence",
    "coherence",
    "reach_depth",
    "valence",
    "source_diversity",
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


class VaporFieldEngine:
    """Project one explicit VaporField from source-grounded micro-evidence."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS vapor_field_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    domain_key TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    micro_evidence_json TEXT NOT NULL,
                    vapor_field_json TEXT NOT NULL,
                    selected_evidence_id TEXT,
                    target_evidence_count INTEGER NOT NULL,
                    observed_source_diversity_count INTEGER NOT NULL,
                    vapor_burst_present INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_vapor_field
                    ON vapor_field_evaluations(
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
            "source_capability": "CAP-114",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "2026-09-17 Architecture Refinement Addendum",
            "source_packet": "subthreshold evidence",
            "source_semantic": "micro-evidence stack",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/VaporModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "vapor_means_detectable_deeper_traffic_without_durable_selection": True,
            "vapor_proxy_means_uncalibrated_detectable_reach_not_quantity": True,
            "field_axes": list(FIELD_KEYS),
            "no_calibrated_measurement_does_not_prove_no_traffic": True,
            "historical_measurements_are_not_backfilled": True,
            "vapor_burst_does_not_promote_selection": True,
            "vapor_burst_does_not_promote_enactment": True,
            "sensor_wetting_does_not_equal_occupancy": True,
            "calibratable_does_not_equal_selected": True,
            "selected_does_not_equal_enacted": True,
            "field_formula_invented_here": False,
            "density_inferred_from_message_count": False,
            "persistence_inferred_from_turn_count": False,
            "coherence_inferred_from_density": False,
            "reach_depth_inferred_from_frontier": False,
            "source_diversity_field_inferred_from_count": False,
            "valence_inferred_from_information_volume": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_frontier": False,
            "evaluation_mutates_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "transaction_146_inspectable_depth_implemented_here": False,
            "sweep03_sensor_deployment_lag_implemented_here": False,
            "sweep03_sensor_wetting_implemented_here": False,
        }

    @classmethod
    def _normalize_field(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": vapor_field must be an object")
        missing = [key for key in FIELD_KEYS if key not in raw]
        if missing:
            raise ValueError(
                ERROR + ": vapor_field missing axes: " + ",".join(missing)
            )
        field = {key: raw.get(key) for key in FIELD_KEYS}
        if any(field[key] is None for key in FIELD_KEYS):
            raise ValueError(ERROR + ": vapor_field axes cannot be null")

        density = cls._clean(field["density"], 80).upper()
        persistence = cls._clean(field["persistence"], 80).upper()
        coherence = cls._clean(field["coherence"], 120).upper()
        if density not in DENSITY_STATES:
            raise ValueError(ERROR + ": invalid VaporDensity state")
        if persistence not in PERSISTENCE_STATES:
            raise ValueError(ERROR + ": invalid VaporPersistence state")
        if coherence not in COHERENCE_STATES:
            raise ValueError(ERROR + ": invalid VaporCoherence state")

        field["density"] = density
        field["persistence"] = persistence
        field["coherence"] = coherence
        _json(field)
        return field

    @classmethod
    def _normalize_evidence(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every micro-evidence item must be an object")
        evidence_id = cls._clean(raw.get("evidence_id"), 300)
        domain_key = cls._clean(raw.get("domain_key"), 160)
        horizon_kind = cls._clean(raw.get("horizon_kind"), 40).lower()
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        source_identity = cls._clean(raw.get("source_identity"), 300)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        event_class = cls._clean(raw.get("event_class"), 120).upper()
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
        vapor_field = None
        if raw.get("vapor_field") is not None:
            vapor_field = cls._normalize_field(raw.get("vapor_field"))
        item = {
            "evidence_id": evidence_id,
            "domain_key": domain_key,
            "horizon_kind": horizon_kind,
            "observed_at": observed_at or None,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "event_class": event_class or None,
            "vapor_field": vapor_field,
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
    def _normalize_stack(
        cls,
        stack: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        if stack is None:
            stack = []
        if not isinstance(stack, list):
            raise ValueError(ERROR + ": micro_evidence_stack must be a list")
        by_id: dict[str, dict[str, Any]] = {}
        for raw in stack:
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
        stack: list[dict[str, Any]],
        *,
        domain_key: str,
        horizon_kind: str,
    ) -> dict[str, Any]:
        target = [
            item
            for item in stack
            if item["domain_key"] == domain_key
            and item["horizon_kind"] == horizon_kind
        ]
        selected = None
        for item in target:
            if item["vapor_field"] is not None:
                selected = item
        source_identities = sorted(
            {item["source_identity"] for item in target}
        )
        burst_records = [
            item
            for item in target
            if item.get("event_class") == "VAPOR_BURST"
        ]
        return {
            "target_evidence": target,
            "selected_evidence": selected,
            "vapor_field": (
                selected["vapor_field"] if selected is not None else None
            ),
            "observed_source_identities": source_identities,
            "observed_source_diversity_count": len(source_identities),
            "vapor_burst_records": burst_records,
            "vapor_burst_present": bool(burst_records),
        }

    @staticmethod
    def _result(projected: dict[str, Any]) -> tuple[str, str]:
        if not projected["target_evidence"]:
            return "UNKNOWN_NO_DOMAIN_MICRO_EVIDENCE", "UNKNOWN_NO_DATA"
        if projected["selected_evidence"] is None:
            return "UNKNOWN_NO_VAPOR_FIELD", "UNKNOWN_NO_DATA"
        return "VAPOR_FIELD_RESOLVED", "STATE_RESOLVED"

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
        item["micro_evidence_stack"] = json.loads(
            item.pop("micro_evidence_json")
        )
        item["vapor_field"] = json.loads(item.pop("vapor_field_json"))
        item["vapor_burst_present"] = bool(item["vapor_burst_present"])
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/VaporModel"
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
        micro_evidence_stack: list[dict[str, Any]] | None = None,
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
        stack = self._normalize_stack(micro_evidence_stack)
        projected = self._project(
            stack,
            domain_key=domain_key,
            horizon_kind=horizon_kind,
        )
        selected = projected["selected_evidence"]
        selected_evidence_id = (
            selected["evidence_id"] if selected is not None else None
        )
        result_state, status = self._result(projected)
        source_manifest = {
            "micro_evidence_stack": stack,
            "target_evidence": projected["target_evidence"],
            "selected_evidence": selected,
            "vapor_burst_records": projected["vapor_burst_records"],
            "projection": {
                "semantic": "VaporField",
                "domain_key": domain_key,
                "horizon_kind": horizon_kind,
                "vapor_field": projected["vapor_field"],
                "selected_evidence_id": selected_evidence_id,
                "target_evidence_count": len(projected["target_evidence"]),
                "observed_source_identities": projected[
                    "observed_source_identities"
                ],
                "observed_source_diversity_count": projected[
                    "observed_source_diversity_count"
                ],
                "vapor_burst_present": projected["vapor_burst_present"],
                "field_selection_rule": "latest_explicit_same_domain_same_horizon",
                "source_diversity_count_overrides_explicit_field": False,
                "vapor_burst_auto_generates_field": False,
                "message_count_infers_density": False,
                "turn_count_infers_persistence": False,
                "density_infers_coherence": False,
                "frontier_infers_reach_depth": False,
                "information_volume_infers_positive_valence": False,
                "historical_measurement_backfilled": False,
                "missing_calibrated_measurement_interpreted_as_no_traffic": False,
                "selection_promotion_applied": False,
                "enactment_promotion_applied": False,
                "formal_selection_inference_applied": False,
                "consent_inference_applied": False,
                "gate_state_rewritten": False,
                "frontier_rewritten": False,
                "relationship_title_inferred": False,
                "relationship_state_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            {
                "relation_id": relation_id,
                "domain_key": domain_key,
                "horizon_kind": horizon_kind,
                "micro_evidence_stack": stack,
                "vapor_field": projected["vapor_field"],
                "selected_evidence_id": selected_evidence_id,
                "target_evidence_count": len(projected["target_evidence"]),
                "observed_source_diversity_count": projected[
                    "observed_source_diversity_count"
                ],
                "vapor_burst_present": projected["vapor_burst_present"],
                "result_state": result_state,
                "status": status,
                "source_manifest": source_manifest,
            }
        )
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM vapor_field_evaluations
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

        evaluation_id = "rel-vapor-field-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO vapor_field_evaluations(
                    evaluation_id,relation_id,domain_key,horizon_kind,
                    micro_evidence_json,vapor_field_json,selected_evidence_id,
                    target_evidence_count,observed_source_diversity_count,
                    vapor_burst_present,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    domain_key,
                    horizon_kind,
                    _json(stack),
                    _json(projected["vapor_field"]),
                    selected_evidence_id,
                    len(projected["target_evidence"]),
                    projected["observed_source_diversity_count"],
                    int(projected["vapor_burst_present"]),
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
                SELECT * FROM vapor_field_evaluations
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
                SELECT * FROM vapor_field_evaluations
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
                SELECT * FROM vapor_field_evaluations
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
        stack = source.get("micro_evidence_stack")
        projection = source.get("projection")
        if not isinstance(stack, list):
            errors.append("micro_evidence_stack_manifest_not_list")
            stack = []
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object")
            projection = {}

        try:
            expected_stack = self._normalize_stack(stack)
        except ValueError:
            expected_stack = []
            errors.append("micro_evidence_normalization_failed")
        if item["micro_evidence_stack"] != expected_stack:
            errors.append("micro_evidence_stack_mismatch")

        projected = self._project(
            expected_stack,
            domain_key=item["domain_key"],
            horizon_kind=item["horizon_kind"],
        )
        selected = projected["selected_evidence"]
        selected_id = selected["evidence_id"] if selected is not None else None
        expected_result, expected_status = self._result(projected)

        comparisons = {
            "vapor_field": projected["vapor_field"],
            "selected_evidence_id": selected_id,
            "target_evidence_count": len(projected["target_evidence"]),
            "observed_source_diversity_count": projected[
                "observed_source_diversity_count"
            ],
            "vapor_burst_present": projected["vapor_burst_present"],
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
        if source.get("selected_evidence") != selected:
            errors.append("selected_evidence_mismatch")
        if source.get("vapor_burst_records") != projected[
            "vapor_burst_records"
        ]:
            errors.append("vapor_burst_records_mismatch")

        expected_projection = {
            "semantic": "VaporField",
            "domain_key": item["domain_key"],
            "horizon_kind": item["horizon_kind"],
            "vapor_field": projected["vapor_field"],
            "selected_evidence_id": selected_id,
            "target_evidence_count": len(projected["target_evidence"]),
            "observed_source_identities": projected[
                "observed_source_identities"
            ],
            "observed_source_diversity_count": projected[
                "observed_source_diversity_count"
            ],
            "vapor_burst_present": projected["vapor_burst_present"],
        }
        for key, expected in expected_projection.items():
            if projection.get(key) != expected:
                errors.append(key + "_projection_mismatch")

        for key in (
            "source_diversity_count_overrides_explicit_field",
            "vapor_burst_auto_generates_field",
            "message_count_infers_density",
            "turn_count_infers_persistence",
            "density_infers_coherence",
            "frontier_infers_reach_depth",
            "information_volume_infers_positive_valence",
            "historical_measurement_backfilled",
            "missing_calibrated_measurement_interpreted_as_no_traffic",
            "selection_promotion_applied",
            "enactment_promotion_applied",
            "formal_selection_inference_applied",
            "consent_inference_applied",
            "gate_state_rewritten",
            "frontier_rewritten",
            "relationship_title_inferred",
            "relationship_state_rewritten",
        ):
            if projection.get(key) is not False:
                errors.append(key + "_claim")
        if (
            projection.get("field_selection_rule")
            != "latest_explicit_same_domain_same_horizon"
        ):
            errors.append("field_selection_rule_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            {
                "relation_id": item["relation_id"],
                "domain_key": item["domain_key"],
                "horizon_kind": item["horizon_kind"],
                "micro_evidence_stack": item["micro_evidence_stack"],
                "vapor_field": item["vapor_field"],
                "selected_evidence_id": item["selected_evidence_id"],
                "target_evidence_count": item["target_evidence_count"],
                "observed_source_diversity_count": item[
                    "observed_source_diversity_count"
                ],
                "vapor_burst_present": item["vapor_burst_present"],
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
    "COHERENCE_STATES",
    "DENSITY_STATES",
    "ERROR",
    "FIELD_KEYS",
    "PERSISTENCE_STATES",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "VaporFieldEngine",
]
