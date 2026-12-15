"""CAP-107 Known/Observed/Shadow epistemic overlay.

Transaction 09 imports reviewed Learning Thor relationship snapshots with
per-coordinate observability. Transaction 138 exposes those epistemic tiers
without rewriting source state or treating observability as authority over
formal choice, enactment, relationship title, gates, or consent.

Known, observed, shadow, and unknown remain distinct source states. Confidence
does not promote one epistemic tier into another, and missing coverage is not
negative evidence.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-KNOWN-OBSERVED-SHADOW-OVERLAY-1.0"
ERROR = "MSC-RC-KNOWN-OBSERVED-SHADOW-001"
PRIMARY_AUTHORITY_LAW = "AUTH-026"
AUTHORITY_LAWS = (
    "AUTH-020",
    "AUTH-024",
    "AUTH-025",
    "AUTH-026",
    "AUTH-027",
    "AUTH-030",
    "AUTH-032",
    "AUTH-034",
    "AUTH-035",
    "AUTH-036",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
)
OBSERVABILITY_ORDER = ("known", "observed", "shadow", "unknown")


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class KnownObservedShadowOverlayEngine:
    """Project one explicit snapshot into exact epistemic observability tiers."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS known_observed_shadow_evaluations (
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
                CREATE INDEX IF NOT EXISTS idx_known_observed_shadow
                    ON known_observed_shadow_evaluations(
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
            "source_capability": "CAP-107",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "Known-Observed-Shadow Addendum 2026-09-18",
            "source_packet": "packet/aggregate review",
            "source_semantic": "evidence stack + coverage",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/EpistemicOverlay",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "explicit_snapshot_binding_required": True,
            "observability_order": list(OBSERVABILITY_ORDER),
            "known_distinct_from_observed": True,
            "observed_distinct_from_shadow": True,
            "shadow_distinct_from_unknown": True,
            "unknown_distinct_from_missing": True,
            "confidence_promotes_observability_tier": False,
            "repetition_promotes_observability_tier": False,
            "dashboard_promotes_observability_tier": False,
            "missing_observation_is_negative_evidence": False,
            "unsampled_is_inactivity": False,
            "censored_is_inactivity": False,
            "observability_tier_overrides_formal_selection": False,
            "observability_tier_overrides_enactment": False,
            "observability_tier_overrides_relationship_title": False,
            "observability_tier_overrides_gate_state": False,
            "observability_tier_overrides_consent": False,
            "overlay_mutates_snapshot": False,
            "overlay_mutates_process_state": False,
            "overlay_mutates_formal_state": False,
            "overlay_mutates_enactment": False,
            "overlay_mutates_gate_state": False,
            "overlay_mutates_consent": False,
            "overlay_mutates_calibration": False,
            "historical_snapshot_rewritten": False,
            "historical_projection_requires_explicit_receipt": True,
            "old_snapshot_silently_reinterpreted": False,
            "source_horizon_disclosure_preserved": True,
            "historical_live_lane_preserved": True,
            "transaction_139_local_nonproof_aggregate_absence_implemented_here": False,
            "transaction_140_love_epistemic_separation_implemented_here": False,
        }

    def _load_snapshot(
        self,
        *,
        relation_id: str,
        snapshot_id: str,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
        snapshot = self.store.get_snapshot(snapshot_id)
        if snapshot.get("relation_id") != relation_id:
            raise ValueError(ERROR + ": snapshot does not belong to relation")

        coordinates = [
            dict(item)
            for item in (snapshot.get("coordinates") or [])
        ]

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
            "coordinates": coordinates,
            "migration_lineage": migration,
        }
        return manifest, coordinates, lane

    @staticmethod
    def _tier_records(
        coordinates: list[dict[str, Any]],
    ) -> dict[str, list[dict[str, Any]]]:
        tiers = {key: [] for key in OBSERVABILITY_ORDER}
        for coordinate in coordinates:
            tier = str(
                coordinate.get("observability") or "unknown"
            ).lower()
            if tier not in tiers:
                tier = "unknown"
            tiers[tier].append(coordinate)
        for tier in OBSERVABILITY_ORDER:
            tiers[tier] = sorted(
                tiers[tier],
                key=lambda item: (
                    str(item.get("node_key") or "").upper(),
                    str(item.get("coordinate_key") or "").lower(),
                ),
            )
        return tiers

    @staticmethod
    def _tier_counts(
        tier_records: dict[str, list[dict[str, Any]]],
    ) -> dict[str, int]:
        return {
            tier: len(tier_records.get(tier) or [])
            for tier in OBSERVABILITY_ORDER
        }

    @staticmethod
    def _result(
        coordinates: list[dict[str, Any]],
    ) -> tuple[str, str]:
        if not coordinates:
            return "UNKNOWN_NO_EVIDENCE_STACK", "UNKNOWN_NO_DATA"
        return "KNOWN_OBSERVED_SHADOW_OVERLAY_RESOLVED", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        snapshot_id: str,
        state_lane: str,
        tier_counts: dict[str, int],
        tier_records: dict[str, list[dict[str, Any]]],
        result_state: str,
        status: str,
        snapshot_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "snapshot_id": snapshot_id,
                    "state_lane": state_lane,
                    "tier_counts": tier_counts,
                    "tier_records": tier_records,
                    "result_state": result_state,
                    "status": status,
                    "snapshot_manifest": snapshot_manifest,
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
        raw_counts = json.loads(item.pop("tier_counts_json"))
        item["tier_counts"] = {
            tier: int(raw_counts.get(tier) or 0)
            for tier in OBSERVABILITY_ORDER
        }
        raw_records = json.loads(item.pop("tier_records_json"))
        item["tier_records"] = {
            tier: list(raw_records.get(tier) or [])
            for tier in OBSERVABILITY_ORDER
        }
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/EpistemicOverlay"
        item["snapshot_mutated"] = False
        item["snapshot_reinterpreted"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        snapshot_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        snapshot_id = self._clean(snapshot_id, 300)
        if not all((relation_id, snapshot_id)):
            raise ValueError(
                ERROR + ": relation_id and snapshot_id are required"
            )
        self.store.get_relation(relation_id)
        snapshot, coordinates, lane = self._load_snapshot(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
        )
        tier_records = self._tier_records(coordinates)
        tier_counts = self._tier_counts(tier_records)
        result_state, status = self._result(coordinates)
        source_manifest = {
            "snapshot": snapshot,
            "projection": {
                "semantic": "durable Known/Observed/Shadow epistemic overlay",
                "observability_order": list(OBSERVABILITY_ORDER),
                "state_lane": lane,
                "explicit_projection": True,
                "coverage_total": len(coordinates),
                "tier_counts": tier_counts,
                "confidence_based_promotion_applied": False,
                "repetition_based_promotion_applied": False,
                "unknown_mapped_to_shadow": False,
                "missing_mapped_to_unknown_coordinate": False,
                "negative_evidence_inferred_from_missing": False,
                "formal_selection_inference_applied": False,
                "enactment_inference_applied": False,
                "relationship_title_inference_applied": False,
                "gate_inference_applied": False,
                "consent_inference_applied": False,
                "snapshot_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            snapshot_id=snapshot_id,
            state_lane=lane,
            tier_counts=tier_counts,
            tier_records=tier_records,
            result_state=result_state,
            status=status,
            snapshot_manifest=snapshot,
        )
        fingerprint = self._fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM known_observed_shadow_evaluations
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

        evaluation_id = "rel-kos-overlay-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO known_observed_shadow_evaluations(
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
                SELECT * FROM known_observed_shadow_evaluations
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
                SELECT * FROM known_observed_shadow_evaluations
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
                SELECT * FROM known_observed_shadow_evaluations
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
        snapshot = source.get("snapshot")
        projection = source.get("projection")
        if not isinstance(snapshot, dict):
            errors.append("snapshot_manifest_not_object")
            snapshot = {}
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object")
            projection = {}

        if snapshot.get("snapshot_id") != item["snapshot_id"]:
            errors.append("snapshot_id_mismatch")
        if snapshot.get("relation_id") != item["relation_id"]:
            errors.append("snapshot_relation_mismatch")
        if (
            projection.get("semantic")
            != "durable Known/Observed/Shadow epistemic overlay"
        ):
            errors.append("epistemic_overlay_semantic_mismatch")
        if projection.get("observability_order") != list(OBSERVABILITY_ORDER):
            errors.append("observability_order_mismatch")
        if projection.get("state_lane") != item["state_lane"]:
            errors.append("state_lane_mismatch")
        if projection.get("explicit_projection") is not True:
            errors.append("projection_not_explicit")
        for key in (
            "confidence_based_promotion_applied",
            "repetition_based_promotion_applied",
            "unknown_mapped_to_shadow",
            "missing_mapped_to_unknown_coordinate",
            "negative_evidence_inferred_from_missing",
            "formal_selection_inference_applied",
            "enactment_inference_applied",
            "relationship_title_inference_applied",
            "gate_inference_applied",
            "consent_inference_applied",
            "snapshot_rewritten",
        ):
            if projection.get(key) is not False:
                errors.append(key + "_claim")

        coordinates = snapshot.get("coordinates")
        if not isinstance(coordinates, list):
            errors.append("snapshot_coordinates_not_list")
            coordinates = []
        expected_records = self._tier_records(coordinates)
        expected_counts = self._tier_counts(expected_records)
        expected_result, expected_status = self._result(coordinates)
        if item["tier_records"] != expected_records:
            errors.append("tier_records_mismatch")
        if item["tier_counts"] != expected_counts:
            errors.append("tier_counts_mismatch")
        if projection.get("tier_counts") != expected_counts:
            errors.append("projection_tier_counts_mismatch")
        if projection.get("coverage_total") != len(coordinates):
            errors.append("coverage_total_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            snapshot_id=item["snapshot_id"],
            state_lane=item["state_lane"],
            tier_counts=item["tier_counts"],
            tier_records=item["tier_records"],
            result_state=item["result_state"],
            status=item["status"],
            snapshot_manifest=snapshot,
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
            "snapshot_mutated": False,
            "snapshot_reinterpreted": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "OBSERVABILITY_ORDER",
    "PRIMARY_AUTHORITY_LAW",
    "KnownObservedShadowOverlayEngine",
    "SCHEMA",
]
