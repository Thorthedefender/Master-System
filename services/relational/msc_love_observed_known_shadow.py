"""CAP-109 love observed/known/shadow semantic overlay.

Love-relevant evidence must keep its epistemic tier. Known, observed, shadow,
and unknown are separate states; confidence, repetition, generic relationship
observability, or downstream presentation cannot silently promote one tier into
another. This receipt records explicit upstream love-relevant evidence without
turning it into relationship title, selection, enactment, reciprocity, gates,
or consent.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-LOVE-OBSERVED-KNOWN-SHADOW-1.0"
ERROR = "MSC-RC-LOVE-OBSERVED-KNOWN-SHADOW-001"
PRIMARY_AUTHORITY_LAW = "AUTH-026"
AUTHORITY_LAWS = (
    "AUTH-020",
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
EPISTEMIC_TIERS = ("known", "observed", "shadow", "unknown")


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LoveObservedKnownShadowEngine:
    """Persist explicit love-relevant evidence without epistemic collapse."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS love_observed_known_shadow_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    state_lane TEXT NOT NULL,
                    tier_counts_json TEXT NOT NULL,
                    tier_records_json TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(snapshot_id) REFERENCES snapshots(snapshot_id)
                );
                CREATE INDEX IF NOT EXISTS idx_love_observed_known_shadow
                    ON love_observed_known_shadow_evaluations(
                        relation_id,snapshot_id,created_at DESC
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

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-109",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "Known-Observed-Shadow Addendum",
            "source_packet": "love-relevant evidence",
            "source_semantic": "love-related evidence + epistemic tier",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/SemanticOverlay",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "epistemic_tiers": list(EPISTEMIC_TIERS),
            "known_distinct_from_observed": True,
            "observed_distinct_from_shadow": True,
            "shadow_distinct_from_unknown": True,
            "unknown_distinct_from_missing": True,
            "upstream_tier_is_preserved_exactly": True,
            "content_parser_infers_love_tier": False,
            "confidence_promotes_love_tier": False,
            "repetition_promotes_love_tier": False,
            "generic_snapshot_observability_promotes_love_tier": False,
            "single_packet_establishes_love": False,
            "mixed_tiers_are_collapsed": False,
            "shadow_is_treated_as_observed": False,
            "observed_is_treated_as_known": False,
            "known_love_implies_reciprocity": False,
            "known_love_implies_exclusivity": False,
            "love_tier_implies_formal_selection": False,
            "love_tier_implies_relationship_title": False,
            "love_tier_implies_enactment": False,
            "love_tier_implies_gate_state": False,
            "love_tier_implies_consent": False,
            "evaluation_mutates_snapshot": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "historical_snapshot_rewritten": False,
            "source_horizon_disclosure_preserved": True,
            "historical_live_lane_preserved": True,
            "cap_364_no_single_packet_love_promotion_implemented_here": False,
            "cap_365_aggregate_love_promotion_criteria_implemented_here": False,
        }

    def _load_snapshot(
        self,
        *,
        relation_id: str,
        snapshot_id: str,
    ) -> tuple[dict[str, Any], str]:
        snapshot = self.store.get_snapshot(snapshot_id)
        if snapshot.get("relation_id") != relation_id:
            raise ValueError(ERROR + ": snapshot does not belong to relation")

        migration = None
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM relational_migration_wall_snapshots
                WHERE snapshot_id=? AND relation_id=?
                """,
                (snapshot_id, relation_id),
            ).fetchone()
        if row is not None:
            migration = dict(row)
            migration["usable_as_current_seed"] = bool(
                migration["usable_as_current_seed"]
            )
            migration["metadata"] = self._decode(
                migration.pop("metadata_json"),
                {},
            )
            if (
                migration["state_role"] == "current_authoritative_seed"
                and migration["usable_as_current_seed"]
            ):
                lane = "migration_current_authoritative_seed"
            else:
                lane = "historical_migration_snapshot"
        else:
            kind = self._clean(snapshot.get("snapshot_kind"), 80).lower()
            lane = {
                "live": "native_live_snapshot",
                "eod": "native_eod_snapshot",
                "post_event": "native_post_event_snapshot",
                "pre_event": "native_pre_event_snapshot",
                "baseline": "native_baseline_snapshot",
            }.get(kind, "native_snapshot")

        manifest = {
            "snapshot_id": snapshot["snapshot_id"],
            "relation_id": snapshot["relation_id"],
            "snapshot_kind": snapshot["snapshot_kind"],
            "as_of_time": snapshot["as_of_time"],
            "model_epoch": snapshot["model_epoch"],
            "architecture_version": snapshot["architecture_version"],
            "measurement_architecture": snapshot["measurement_architecture"],
            "parent_snapshot_id": snapshot["parent_snapshot_id"],
            "event_id": snapshot["event_id"],
            "immutable": bool(snapshot["immutable"]),
            "note": snapshot["note"],
            "created_at": snapshot["created_at"],
            "coordinates": [
                dict(item)
                for item in (snapshot.get("coordinates") or [])
            ],
            "migration_lineage": migration,
        }
        return manifest, lane

    def _normalize_evidence(
        self,
        evidence: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        if evidence is None:
            evidence = []
        if not isinstance(evidence, list):
            raise ValueError(ERROR + ": love_evidence must be a list")

        normalized: dict[str, dict[str, Any]] = {}
        for raw in evidence:
            if not isinstance(raw, dict):
                raise ValueError(ERROR + ": each love_evidence item must be an object")
            evidence_id = self._clean(raw.get("evidence_id"), 300)
            if not evidence_id:
                raise ValueError(ERROR + ": evidence_id is required")
            tier = self._clean(
                raw.get("epistemic_tier") or raw.get("tier"),
                40,
            ).lower()
            if tier not in EPISTEMIC_TIERS:
                raise ValueError(
                    ERROR
                    + ": epistemic_tier must be known, observed, shadow, or unknown"
                )
            metadata = raw.get("metadata")
            if not isinstance(metadata, dict):
                metadata = {}
            item = {
                "evidence_id": evidence_id,
                "epistemic_tier": tier,
                "source_ref": self._clean(raw.get("source_ref"), 1000),
                "source_type": self._clean(raw.get("source_type"), 200),
                "statement": self._clean(raw.get("statement"), 8000),
                "event_time": self._clean(raw.get("event_time"), 100),
                "available_to_engine_at": self._clean(
                    raw.get("available_to_engine_at"),
                    100,
                ),
                "counterpart_generated": bool(
                    raw.get("counterpart_generated", False)
                ),
                "metadata": metadata,
            }
            existing = normalized.get(evidence_id)
            if existing is not None and existing != item:
                raise ValueError(
                    ERROR + ": conflicting duplicate evidence_id " + evidence_id
                )
            normalized[evidence_id] = item
        return [normalized[key] for key in sorted(normalized)]

    @staticmethod
    def _tier_records(
        evidence: list[dict[str, Any]],
    ) -> dict[str, list[dict[str, Any]]]:
        tiers = {tier: [] for tier in EPISTEMIC_TIERS}
        for item in evidence:
            tiers[item["epistemic_tier"]].append(item)
        return tiers

    @staticmethod
    def _tier_counts(
        records: dict[str, list[dict[str, Any]]],
    ) -> dict[str, int]:
        return {
            tier: len(records.get(tier) or [])
            for tier in EPISTEMIC_TIERS
        }

    @staticmethod
    def _result(
        evidence: list[dict[str, Any]],
    ) -> tuple[str, str]:
        if not evidence:
            return "UNKNOWN_NO_LOVE_RELEVANT_EVIDENCE", "UNKNOWN_NO_DATA"
        if all(item.get("epistemic_tier") == "unknown" for item in evidence):
            return "UNKNOWN_LOVE_EPISTEMIC_TIER_UNRESOLVED", "UNKNOWN_NO_DATA"
        return "LOVE_EPISTEMIC_SEPARATION_RESOLVED", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(payload: dict[str, Any]) -> str:
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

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
        raw_counts = json.loads(item.pop("tier_counts_json"))
        item["tier_counts"] = {
            tier: int(raw_counts.get(tier) or 0)
            for tier in EPISTEMIC_TIERS
        }
        raw_records = json.loads(item.pop("tier_records_json"))
        item["tier_records"] = {
            tier: list(raw_records.get(tier) or [])
            for tier in EPISTEMIC_TIERS
        }
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/SemanticOverlay"
        item["snapshot_mutated"] = False
        item["relationship_state_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        snapshot_id: str,
        love_evidence: list[dict[str, Any]] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        snapshot_id = self._clean(snapshot_id, 300)
        if not relation_id or not snapshot_id:
            raise ValueError(
                ERROR + ": relation_id and snapshot_id are required"
            )
        self.store.get_relation(relation_id)
        snapshot, lane = self._load_snapshot(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
        )
        evidence = self._normalize_evidence(love_evidence)
        tier_records = self._tier_records(evidence)
        tier_counts = self._tier_counts(tier_records)
        result_state, status = self._result(evidence)
        source_manifest = {
            "context_snapshot": snapshot,
            "love_evidence": evidence,
            "projection": {
                "semantic": "Love observed/known/shadow separation",
                "explicit_love_evidence_binding": True,
                "upstream_epistemic_tier_preserved": True,
                "epistemic_tiers": list(EPISTEMIC_TIERS),
                "tier_counts": tier_counts,
                "generic_snapshot_observability_used_as_love_evidence": False,
                "content_based_love_inference_applied": False,
                "confidence_based_promotion_applied": False,
                "repetition_based_promotion_applied": False,
                "single_packet_love_promotion_applied": False,
                "observed_promoted_to_known": False,
                "shadow_promoted_to_observed": False,
                "unknown_promoted_to_shadow": False,
                "reciprocity_inference_applied": False,
                "exclusivity_inference_applied": False,
                "formal_selection_inference_applied": False,
                "relationship_title_inference_applied": False,
                "enactment_inference_applied": False,
                "gate_inference_applied": False,
                "consent_inference_applied": False,
                "snapshot_rewritten": False,
                "relationship_state_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            {
                "relation_id": relation_id,
                "snapshot_id": snapshot_id,
                "state_lane": lane,
                "tier_counts": tier_counts,
                "tier_records": tier_records,
                "result_state": result_state,
                "status": status,
                "source_manifest": source_manifest,
            }
        )
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM love_observed_known_shadow_evaluations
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

        evaluation_id = "rel-love-epistemic-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO love_observed_known_shadow_evaluations(
                    evaluation_id,relation_id,snapshot_id,state_lane,
                    tier_counts_json,tier_records_json,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    snapshot_id,
                    lane,
                    _json(tier_counts),
                    _json(tier_records),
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
                SELECT * FROM love_observed_known_shadow_evaluations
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
                SELECT * FROM love_observed_known_shadow_evaluations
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
                SELECT * FROM love_observed_known_shadow_evaluations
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
        snapshot = source.get("context_snapshot")
        evidence = source.get("love_evidence")
        projection = source.get("projection")
        if not isinstance(snapshot, dict):
            errors.append("context_snapshot_manifest_not_object")
            snapshot = {}
        if not isinstance(evidence, list):
            errors.append("love_evidence_manifest_not_list")
            evidence = []
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object")
            projection = {}

        if snapshot.get("snapshot_id") != item["snapshot_id"]:
            errors.append("snapshot_id_mismatch")
        if snapshot.get("relation_id") != item["relation_id"]:
            errors.append("snapshot_relation_mismatch")
        if (
            projection.get("semantic")
            != "Love observed/known/shadow separation"
        ):
            errors.append("semantic_mismatch")
        if projection.get("epistemic_tiers") != list(EPISTEMIC_TIERS):
            errors.append("epistemic_tiers_mismatch")
        if projection.get("explicit_love_evidence_binding") is not True:
            errors.append("love_evidence_binding_not_explicit")
        if projection.get("upstream_epistemic_tier_preserved") is not True:
            errors.append("upstream_epistemic_tier_not_preserved")

        for key in (
            "generic_snapshot_observability_used_as_love_evidence",
            "content_based_love_inference_applied",
            "confidence_based_promotion_applied",
            "repetition_based_promotion_applied",
            "single_packet_love_promotion_applied",
            "observed_promoted_to_known",
            "shadow_promoted_to_observed",
            "unknown_promoted_to_shadow",
            "reciprocity_inference_applied",
            "exclusivity_inference_applied",
            "formal_selection_inference_applied",
            "relationship_title_inference_applied",
            "enactment_inference_applied",
            "gate_inference_applied",
            "consent_inference_applied",
            "snapshot_rewritten",
            "relationship_state_rewritten",
        ):
            if projection.get(key) is not False:
                errors.append(key + "_claim")

        try:
            expected_evidence = self._normalize_evidence(evidence)
        except ValueError:
            errors.append("love_evidence_normalization_failed")
            expected_evidence = []
        expected_records = self._tier_records(expected_evidence)
        expected_counts = self._tier_counts(expected_records)
        expected_result, expected_status = self._result(expected_evidence)
        if item["tier_records"] != expected_records:
            errors.append("tier_records_mismatch")
        if item["tier_counts"] != expected_counts:
            errors.append("tier_counts_mismatch")
        if projection.get("tier_counts") != expected_counts:
            errors.append("projection_tier_counts_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            {
                "relation_id": item["relation_id"],
                "snapshot_id": item["snapshot_id"],
                "state_lane": item["state_lane"],
                "tier_counts": item["tier_counts"],
                "tier_records": item["tier_records"],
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
            "snapshot_mutated": False,
            "relationship_state_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "EPISTEMIC_TIERS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "LoveObservedKnownShadowEngine",
    "SCHEMA",
]
