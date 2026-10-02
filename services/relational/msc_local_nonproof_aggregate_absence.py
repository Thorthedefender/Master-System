"""CAP-108 LocalNonProof vs AggregateAbsence analytics.

A local packet can be inconclusive without erasing stronger aggregate history.
Missing, unsampled, censored, shadow, or unknown local coverage is not itself
aggregate absence. This engine compares one explicit local snapshot with an
explicit set of same-relation aggregate-history snapshots and fails closed when
aggregate absence is not independently established.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

SCHEMA = "MSC-LOCAL-NONPROOF-AGGREGATE-ABSENCE-1.0"
ERROR = "MSC-RC-LOCAL-NONPROOF-AGGREGATE-ABSENCE-001"
PRIMARY_AUTHORITY_LAW = "AUTH-027"
AUTHORITY_LAWS = (
    "AUTH-020","AUTH-026","AUTH-027","AUTH-028","AUTH-030",
    "AUTH-032","AUTH-034","AUTH-035","AUTH-038","AUTH-039",
)
OBSERVABILITY_ORDER = ("known","observed","shadow","unknown")


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LocalNonProofAggregateAbsenceEngine:
    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS local_nonproof_aggregate_absence_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_snapshot_id TEXT NOT NULL,
                    aggregate_snapshot_ids_json TEXT NOT NULL,
                    local_summary_json TEXT NOT NULL,
                    aggregate_summary_json TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(local_snapshot_id) REFERENCES snapshots(snapshot_id)
                );
                CREATE INDEX IF NOT EXISTS idx_local_nonproof_aggregate_absence
                    ON local_nonproof_aggregate_absence_evaluations(
                        relation_id,local_snapshot_id,created_at DESC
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
            "source_capability": "CAP-108",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "Known-Observed-Shadow Addendum",
            "source_packet": "local nonproof",
            "source_semantic": "local packet + aggregate history",
            "work_type": "ANALYTICS",
            "owner": "RelationshipState/EpistemicOverlay",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "local_nonproof_equals_aggregate_absence": False,
            "missing_observation_is_negative_evidence": False,
            "missing_observation_is_inactivity": False,
            "unknown_is_aggregate_absence": False,
            "shadow_is_aggregate_absence": False,
            "single_packet_can_erase_aggregate_history": False,
            "duplicate_burst_can_establish_aggregate_absence": False,
            "shared_ancestry_can_be_double_counted": False,
            "aggregate_absence_requires_independent_qualifying_evidence": True,
            "aggregate_absence_inferred_from_missing_history": False,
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
            "transaction_140_love_epistemic_separation_implemented_here": False,
        }

    def _snapshot_manifest(self, relation_id: str, snapshot_id: str) -> dict[str, Any]:
        snapshot = self.store.get_snapshot(snapshot_id)
        if snapshot.get("relation_id") != relation_id:
            raise ValueError(ERROR + ": snapshot does not belong to relation")
        coordinates = [dict(item) for item in (snapshot.get("coordinates") or [])]
        return {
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
        }

    @staticmethod
    def _summary(snapshot: dict[str, Any]) -> dict[str, Any]:
        counts = {tier: 0 for tier in OBSERVABILITY_ORDER}
        for coordinate in snapshot.get("coordinates") or []:
            tier = str(coordinate.get("observability") or "unknown").lower()
            if tier not in counts:
                tier = "unknown"
            counts[tier] += 1
        direct = counts["known"] + counts["observed"]
        aggregate_support = direct + counts["shadow"]
        total = sum(counts.values())
        return {
            "snapshot_id": snapshot["snapshot_id"],
            "as_of_time": snapshot["as_of_time"],
            "tier_counts": counts,
            "total_coordinate_records": total,
            "direct_support_count": direct,
            "aggregate_support_count": aggregate_support,
            "local_nonproof": direct == 0,
            "missing_or_unknown_only": total == 0 or aggregate_support == 0,
            "aggregate_absence_established": False,
        }

    @staticmethod
    def _aggregate_summary(items: list[dict[str, Any]]) -> dict[str, Any]:
        tier_counts = {tier: 0 for tier in OBSERVABILITY_ORDER}
        direct = 0
        support = 0
        for item in items:
            counts = item["tier_counts"]
            for tier in OBSERVABILITY_ORDER:
                tier_counts[tier] += int(counts.get(tier) or 0)
            direct += int(item["direct_support_count"])
            support += int(item["aggregate_support_count"])
        return {
            "snapshot_count": len(items),
            "tier_counts": tier_counts,
            "direct_support_count": direct,
            "aggregate_support_count": support,
            "has_aggregate_support": support > 0,
            "aggregate_absence_established": False,
            "aggregate_absence_reason": (
                "not inferred from missing/unknown/shadow coverage; "
                "requires independent qualifying evidence"
            ),
        }

    @staticmethod
    def _result(local: dict[str, Any], aggregate: dict[str, Any]) -> tuple[str, str]:
        if local["local_nonproof"] and aggregate["has_aggregate_support"]:
            return "LOCAL_NONPROOF_AGGREGATE_EVIDENCE_PRESERVED", "STATE_RESOLVED"
        if local["local_nonproof"]:
            return "UNKNOWN_AGGREGATE_ABSENCE_NOT_ESTABLISHED", "UNKNOWN_NO_DATA"
        return "LOCAL_PACKET_HAS_DIRECT_SUPPORT", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(payload: dict[str, Any]) -> str:
        return hashlib.sha256(_json(payload).encode("utf-8")).hexdigest()

    @staticmethod
    def _fingerprint(source_manifest_sha256: str, metadata: dict[str, Any]) -> str:
        return hashlib.sha256(
            _json({
                "source_manifest_sha256": source_manifest_sha256,
                "metadata": metadata,
            }).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["aggregate_snapshot_ids"] = json.loads(item.pop("aggregate_snapshot_ids_json"))
        item["local_summary"] = json.loads(item.pop("local_summary_json"))
        item["aggregate_summary"] = json.loads(item.pop("aggregate_summary_json"))
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/EpistemicOverlay"
        item["snapshot_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        local_snapshot_id: str,
        aggregate_snapshot_ids: list[str] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        local_snapshot_id = self._clean(local_snapshot_id, 300)
        if not relation_id or not local_snapshot_id:
            raise ValueError(ERROR + ": relation_id and local_snapshot_id are required")
        self.store.get_relation(relation_id)

        ids: list[str] = []
        for raw in aggregate_snapshot_ids or []:
            snapshot_id = self._clean(raw, 300)
            if snapshot_id and snapshot_id != local_snapshot_id and snapshot_id not in ids:
                ids.append(snapshot_id)

        local_manifest = self._snapshot_manifest(relation_id, local_snapshot_id)
        aggregate_manifests = [
            self._snapshot_manifest(relation_id, snapshot_id)
            for snapshot_id in ids
        ]
        local_summary = self._summary(local_manifest)
        aggregate_items = [self._summary(item) for item in aggregate_manifests]
        aggregate_summary = self._aggregate_summary(aggregate_items)
        result_state, status = self._result(local_summary, aggregate_summary)

        source_manifest = {
            "local_snapshot": local_manifest,
            "aggregate_snapshots": aggregate_manifests,
            "projection": {
                "semantic": "LocalNonProof vs AggregateAbsence",
                "explicit_local_snapshot_binding": True,
                "explicit_aggregate_history_binding": True,
                "local_nonproof_equals_aggregate_absence": False,
                "missing_history_mapped_to_absence": False,
                "unknown_history_mapped_to_absence": False,
                "shadow_history_erased_by_local_nonproof": False,
                "aggregate_absence_inference_applied": False,
                "snapshot_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash({
            "relation_id": relation_id,
            "local_snapshot_id": local_snapshot_id,
            "aggregate_snapshot_ids": ids,
            "local_summary": local_summary,
            "aggregate_summary": aggregate_summary,
            "result_state": result_state,
            "status": status,
            "source_manifest": source_manifest,
        })
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM local_nonproof_aggregate_absence_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(ERROR + ": existing state readback verification failed")
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-local-nonproof-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO local_nonproof_aggregate_absence_evaluations(
                    evaluation_id,relation_id,local_snapshot_id,
                    aggregate_snapshot_ids_json,local_summary_json,
                    aggregate_summary_json,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id, relation_id, local_snapshot_id, _json(ids),
                    _json(local_summary), _json(aggregate_summary),
                    result_state, status, _json(source_manifest), source_hash,
                    fingerprint, self._clean(note, 8000), _json(metadata), _now(),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM local_nonproof_aggregate_absence_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        item["deduplicated"] = False
        return item

    def list_evaluations(self, relation_id: str, *, limit: int = 200) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM local_nonproof_aggregate_absence_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC,evaluation_id DESC LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        return [self._item(row) for row in rows]

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM local_nonproof_aggregate_absence_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        source = item["source_manifest"]
        local = source.get("local_snapshot") if isinstance(source, dict) else None
        aggregates = source.get("aggregate_snapshots") if isinstance(source, dict) else None
        projection = source.get("projection") if isinstance(source, dict) else None
        if not isinstance(local, dict):
            errors.append("local_snapshot_manifest_not_object"); local = {}
        if not isinstance(aggregates, list):
            errors.append("aggregate_snapshots_manifest_not_list"); aggregates = []
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object"); projection = {}

        if local.get("snapshot_id") != item["local_snapshot_id"]:
            errors.append("local_snapshot_id_mismatch")
        if local.get("relation_id") != item["relation_id"]:
            errors.append("local_snapshot_relation_mismatch")
        aggregate_ids = [x.get("snapshot_id") for x in aggregates if isinstance(x, dict)]
        if aggregate_ids != item["aggregate_snapshot_ids"]:
            errors.append("aggregate_snapshot_ids_mismatch")
        for aggregate in aggregates:
            if not isinstance(aggregate, dict) or aggregate.get("relation_id") != item["relation_id"]:
                errors.append("aggregate_snapshot_relation_mismatch")
                break

        for key in (
            "local_nonproof_equals_aggregate_absence",
            "missing_history_mapped_to_absence",
            "unknown_history_mapped_to_absence",
            "shadow_history_erased_by_local_nonproof",
            "aggregate_absence_inference_applied",
            "snapshot_rewritten",
        ):
            if projection.get(key) is not False:
                errors.append(key + "_claim")

        expected_local = self._summary(local)
        expected_aggregate_items = [
            self._summary(x) for x in aggregates if isinstance(x, dict)
        ]
        expected_aggregate = self._aggregate_summary(expected_aggregate_items)
        expected_result, expected_status = self._result(expected_local, expected_aggregate)
        if item["local_summary"] != expected_local:
            errors.append("local_summary_mismatch")
        if item["aggregate_summary"] != expected_aggregate:
            errors.append("aggregate_summary_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash({
            "relation_id": item["relation_id"],
            "local_snapshot_id": item["local_snapshot_id"],
            "aggregate_snapshot_ids": item["aggregate_snapshot_ids"],
            "local_summary": item["local_summary"],
            "aggregate_summary": item["aggregate_summary"],
            "result_state": item["result_state"],
            "status": item["status"],
            "source_manifest": item["source_manifest"],
        })
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            item["source_manifest_sha256"], item["metadata"]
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
        }


__all__ = [
    "AUTHORITY_LAWS","ERROR","OBSERVABILITY_ORDER","PRIMARY_AUTHORITY_LAW",
    "LocalNonProofAggregateAbsenceEngine","SCHEMA",
]
