"""CAP-119 actor-resolved romantic enactment.

The Learning Thor Enactment Model preserves romantic enactment by actor:
E_R_Thor, E_R_Els, and E_R_Mutual. A unilateral romantic action can establish
one actor lane while the counterpart and mutual lanes remain unestablished.

CAP-120 owns E_R_phys and CAP-121 owns E_REL. This engine rejects those
channels rather than silently absorbing later transaction scope.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-ACTOR-RESOLVED-ROMANTIC-ENACTMENT-1.0"
ERROR = "MSC-RC-ACTOR-ROMANTIC-ENACTMENT-001"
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
ACTOR_LANES = ("E_R_Thor", "E_R_Els", "E_R_Mutual")
RESERVED_LATER_CHANNELS = ("E_R_phys", "E_REL")


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ActorResolvedRomanticEnactmentEngine:
    """Preserve explicit R-enactment independently for Thor, Els, and Mutual."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS actor_romantic_enactment_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    domain_key TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    actor_evidence_json TEXT NOT NULL,
                    actor_states_json TEXT NOT NULL,
                    actor_statuses_json TEXT NOT NULL,
                    selected_evidence_ids_json TEXT NOT NULL,
                    target_evidence_count INTEGER NOT NULL,
                    explicit_counts_json TEXT NOT NULL,
                    contradictions_json TEXT NOT NULL,
                    explicit_values_json TEXT NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_actor_romantic_enactment
                    ON actor_romantic_enactment_evaluations(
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
            "source_capability": "CAP-119",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "Enactment Calibration Audit 2026-09-23",
            "source_packet": "romantic action",
            "source_semantic": "actor-specific evidence",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/EnactmentModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "canonical_actor_lanes": list(ACTOR_LANES),
            "reserved_later_channels": list(RESERVED_LATER_CHANNELS),
            "unilateral_thor_can_exist_without_els": True,
            "unilateral_thor_can_exist_without_mutual": True,
            "unilateral_els_can_exist_without_thor": True,
            "unilateral_els_can_exist_without_mutual": True,
            "thor_plus_els_does_not_imply_mutual": True,
            "mutual_does_not_backfill_individual_lanes": True,
            "counterpart_unread_does_not_create_counterpart_enactment": True,
            "counterpart_unread_does_not_create_mutual_enactment": True,
            "generic_enactment_does_not_create_actor_lane": True,
            "inspectable_depth_does_not_create_actor_lane": True,
            "state_valence_does_not_create_actor_lane": True,
            "selection_does_not_create_actor_lane": True,
            "consent_does_not_create_actor_lane": True,
            "action_rung_does_not_create_actor_lane": True,
            "reciprocity_does_not_create_actor_lane": True,
            "relationship_title_does_not_create_actor_lane": True,
            "observed_morphology_does_not_create_actor_lane": True,
            "missing_actor_lane_interpreted_as_zero_or_negative": False,
            "contradictions_collapsed": False,
            "historical_actor_enactment_promoted_to_current": False,
            "physical_enactment_channel_implemented_here": False,
            "relationship_enactment_channel_implemented_here": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_generic_enactment": False,
            "evaluation_mutates_selection": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
        }

    @classmethod
    def _normalize_evidence(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every actor evidence item must be an object")
        evidence_id = cls._clean(raw.get("evidence_id"), 300)
        domain_key = cls._clean(raw.get("domain_key"), 40).upper()
        horizon_kind = cls._clean(raw.get("horizon_kind"), 40).lower()
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        source_identity = cls._clean(raw.get("source_identity"), 300)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        if domain_key != "R":
            raise ValueError(ERROR + ": actor-resolved romantic enactment requires domain_key R")
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(ERROR + ": horizon_kind must be current or historical")
        if not all((evidence_id, source_ref, source_tier, source_identity)):
            raise ValueError(
                ERROR
                + ": evidence_id, domain_key, horizon_kind, source_ref, "
                + "source_tier, and source_identity are required"
            )
        actor_raw = raw.get("actor_enactment")
        if actor_raw is None:
            actor_raw = {}
        if not isinstance(actor_raw, dict):
            raise ValueError(ERROR + ": actor_enactment must be an object")
        unsupported = sorted(set(actor_raw) - set(ACTOR_LANES))
        if unsupported:
            raise ValueError(
                ERROR
                + ": unsupported actor enactment channel(s): "
                + ",".join(unsupported)
            )
        actor_enactment = {
            lane: actor_raw[lane]
            for lane in ACTOR_LANES
            if lane in actor_raw and actor_raw[lane] is not None
        }
        _json(actor_enactment)
        item = {
            "evidence_id": evidence_id,
            "domain_key": domain_key,
            "horizon_kind": horizon_kind,
            "observed_at": observed_at or None,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "actor_enactment": actor_enactment,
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
            raise ValueError(ERROR + ": actor_evidence must be a list")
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
    def _distinct(items: list[dict[str, Any]], lane: str) -> list[Any]:
        values: list[Any] = []
        seen: set[str] = set()
        for item in items:
            if lane not in item["actor_enactment"]:
                continue
            value = item["actor_enactment"][lane]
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
            if item["domain_key"] == "R"
            and item["horizon_kind"] == horizon_kind
        ]
        states: dict[str, Any] = {}
        statuses: dict[str, str] = {}
        selected_ids: dict[str, str | None] = {}
        explicit_counts: dict[str, int] = {}
        contradictions: dict[str, bool] = {}
        explicit_values: dict[str, list[Any]] = {}
        selected_records: dict[str, dict[str, Any] | None] = {}
        for lane in ACTOR_LANES:
            explicit = [
                item for item in target if lane in item["actor_enactment"]
            ]
            selected = explicit[-1] if explicit else None
            values = cls._distinct(explicit, lane)
            states[lane] = (
                selected["actor_enactment"][lane]
                if selected is not None
                else None
            )
            statuses[lane] = (
                "EXPLICIT_ACTOR_ENACTMENT"
                if selected is not None
                else "UNKNOWN_NO_EXPLICIT_ACTOR_ENACTMENT"
            )
            selected_ids[lane] = (
                selected["evidence_id"] if selected is not None else None
            )
            explicit_counts[lane] = len(explicit)
            contradictions[lane] = len(values) > 1
            explicit_values[lane] = values
            selected_records[lane] = selected
        return {
            "target_evidence": target,
            "actor_states": states,
            "actor_statuses": statuses,
            "selected_evidence_ids": selected_ids,
            "selected_records": selected_records,
            "explicit_counts": explicit_counts,
            "contradictions": contradictions,
            "explicit_values": explicit_values,
        }

    @staticmethod
    def _result(projected: dict[str, Any]) -> tuple[str, str]:
        if not projected["target_evidence"]:
            return "UNKNOWN_NO_ACTOR_ENACTMENT_EVIDENCE", "UNKNOWN_NO_DATA"
        if not any(projected["explicit_counts"].values()):
            return "UNKNOWN_NO_EXPLICIT_ACTOR_ENACTMENT", "UNKNOWN_NO_DATA"
        return "ACTOR_RESOLVED_ROMANTIC_ENACTMENT_RESOLVED", "STATE_RESOLVED"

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
        return {
            "semantic": "Actor-resolved romantic enactment",
            "domain_key": "R",
            "horizon_kind": horizon_kind,
            "canonical_actor_lanes": list(ACTOR_LANES),
            "actor_states": projected["actor_states"],
            "actor_statuses": projected["actor_statuses"],
            "selected_evidence_ids": projected["selected_evidence_ids"],
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_counts": projected["explicit_counts"],
            "contradictions": projected["contradictions"],
            "explicit_values": projected["explicit_values"],
            "actor_lane_rule": "latest_explicit_same_horizon_per_actor_lane",
            "unilateral_thor_infers_els": False,
            "unilateral_thor_infers_mutual": False,
            "unilateral_els_infers_thor": False,
            "unilateral_els_infers_mutual": False,
            "thor_plus_els_infers_mutual": False,
            "mutual_backfills_thor_or_els": False,
            "counterpart_unread_infers_els": False,
            "counterpart_unread_infers_mutual": False,
            "generic_enactment_infers_actor_lane": False,
            "inspectable_depth_infers_actor_lane": False,
            "state_valence_infers_actor_lane": False,
            "selection_infers_actor_lane": False,
            "consent_infers_actor_lane": False,
            "action_rung_infers_actor_lane": False,
            "reciprocity_infers_actor_lane": False,
            "relationship_title_infers_actor_lane": False,
            "observed_morphology_infers_actor_lane": False,
            "physical_channel_projected": False,
            "relationship_channel_projected": False,
            "missing_actor_lane_interpreted_as_zero_or_negative": False,
            "contradictions_collapsed": False,
            "historical_actor_enactment_promoted_to_current": False,
            "generic_enactment_rewritten": False,
            "selection_rewritten": False,
            "gate_state_rewritten": False,
            "relationship_state_rewritten": False,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["actor_evidence"] = json.loads(item.pop("actor_evidence_json"))
        item["actor_states"] = json.loads(item.pop("actor_states_json"))
        item["actor_statuses"] = json.loads(item.pop("actor_statuses_json"))
        item["selected_evidence_ids"] = json.loads(
            item.pop("selected_evidence_ids_json")
        )
        item["explicit_counts"] = json.loads(item.pop("explicit_counts_json"))
        item["contradictions"] = json.loads(item.pop("contradictions_json"))
        item["explicit_values"] = json.loads(item.pop("explicit_values_json"))
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/EnactmentModel"
        item["e_r_thor"] = item["actor_states"].get("E_R_Thor")
        item["e_r_els"] = item["actor_states"].get("E_R_Els")
        item["e_r_mutual"] = item["actor_states"].get("E_R_Mutual")
        item["relationship_state_mutated"] = False
        item["generic_enactment_mutated"] = False
        item["physical_enactment_mutated"] = False
        item["relationship_enactment_mutated"] = False
        item["consent_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        horizon_kind: str,
        actor_evidence: list[dict[str, Any]] | None = None,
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
        evidence = self._normalize_evidence_set(actor_evidence)
        projected = self._project(evidence, horizon_kind=horizon_kind)
        result_state, status = self._result(projected)
        source_manifest = {
            "actor_evidence": evidence,
            "target_evidence": projected["target_evidence"],
            "selected_records": projected["selected_records"],
            "projection": self._projection_manifest(
                projected,
                horizon_kind=horizon_kind,
            ),
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            {
                "relation_id": relation_id,
                "domain_key": "R",
                "horizon_kind": horizon_kind,
                "actor_evidence": evidence,
                "actor_states": projected["actor_states"],
                "actor_statuses": projected["actor_statuses"],
                "selected_evidence_ids": projected["selected_evidence_ids"],
                "target_evidence_count": len(projected["target_evidence"]),
                "explicit_counts": projected["explicit_counts"],
                "contradictions": projected["contradictions"],
                "explicit_values": projected["explicit_values"],
                "result_state": result_state,
                "status": status,
                "source_manifest": source_manifest,
            }
        )
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM actor_romantic_enactment_evaluations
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

        evaluation_id = "rel-actor-romantic-enactment-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO actor_romantic_enactment_evaluations(
                    evaluation_id,relation_id,domain_key,horizon_kind,
                    actor_evidence_json,actor_states_json,actor_statuses_json,
                    selected_evidence_ids_json,target_evidence_count,
                    explicit_counts_json,contradictions_json,
                    explicit_values_json,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    "R",
                    horizon_kind,
                    _json(evidence),
                    _json(projected["actor_states"]),
                    _json(projected["actor_statuses"]),
                    _json(projected["selected_evidence_ids"]),
                    len(projected["target_evidence"]),
                    _json(projected["explicit_counts"]),
                    _json(projected["contradictions"]),
                    _json(projected["explicit_values"]),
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
                SELECT * FROM actor_romantic_enactment_evaluations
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
                SELECT * FROM actor_romantic_enactment_evaluations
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
                SELECT * FROM actor_romantic_enactment_evaluations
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
        evidence = source.get("actor_evidence")
        if not isinstance(evidence, list):
            errors.append("actor_evidence_manifest_not_list")
            evidence = []
        try:
            expected_evidence = self._normalize_evidence_set(evidence)
        except ValueError:
            expected_evidence = []
            errors.append("actor_evidence_normalization_failed")
        if item["actor_evidence"] != expected_evidence:
            errors.append("actor_evidence_mismatch")
        projected = self._project(
            expected_evidence,
            horizon_kind=item["horizon_kind"],
        )
        expected_result, expected_status = self._result(projected)
        comparisons = {
            "actor_states": projected["actor_states"],
            "actor_statuses": projected["actor_statuses"],
            "selected_evidence_ids": projected["selected_evidence_ids"],
            "target_evidence_count": len(projected["target_evidence"]),
            "explicit_counts": projected["explicit_counts"],
            "contradictions": projected["contradictions"],
            "explicit_values": projected["explicit_values"],
        }
        for key, expected in comparisons.items():
            if item[key] != expected:
                errors.append(key + "_mismatch")
        if item["domain_key"] != "R":
            errors.append("domain_key_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")

        expected_source = {
            "actor_evidence": expected_evidence,
            "target_evidence": projected["target_evidence"],
            "selected_records": projected["selected_records"],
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
                "domain_key": item["domain_key"],
                "horizon_kind": item["horizon_kind"],
                "actor_evidence": item["actor_evidence"],
                "actor_states": item["actor_states"],
                "actor_statuses": item["actor_statuses"],
                "selected_evidence_ids": item["selected_evidence_ids"],
                "target_evidence_count": item["target_evidence_count"],
                "explicit_counts": item["explicit_counts"],
                "contradictions": item["contradictions"],
                "explicit_values": item["explicit_values"],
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
            "generic_enactment_mutated": False,
            "physical_enactment_mutated": False,
            "relationship_enactment_mutated": False,
            "consent_mutated": False,
        }


__all__ = [
    "ACTOR_LANES",
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "RESERVED_LATER_CHANNELS",
    "SCHEMA",
    "ActorResolvedRomanticEnactmentEngine",
]
