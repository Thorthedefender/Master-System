"""CAP-115 InspectableDepth projection.

InspectableDepth is the deepest source-grounded telemetry class that can be
inspected for one domain/horizon. It is orthogonal to StateValence, Selection,
and Enactment.

The source defines the canonical depth ordering:
    D_floor < D_live_flow < D_trace/diagnostic

This engine preserves that exact three-class ordering and any finer source-
native inspectable-depth value verbatim. It does not invent a universal numeric
depth scale or infer state valence, selection, enactment, consent, or action
frontier from diagnostic reach.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from services.ingest.msc_source_tier import (
    require_no_observable_depth_frontier, require_no_flow_depth_frontier,
    require_no_selectable_depth_frontier, require_no_selected_depth_frontier,
    require_no_enacted_depth_frontier, require_no_floor_depth_frontier,
    require_no_construction_depth_frontier,
)


SCHEMA = "MSC-INSPECTABLE-DEPTH-1.0"
ERROR = "MSC-RC-INSPECTABLE-DEPTH-001"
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
DEPTH_CLASS_ORDER = {
    "FLOOR": 0,
    "LIVE_FLOW": 1,
    "TRACE_DIAGNOSTIC": 2,
}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class InspectableDepthEngine:
    """Project deepest explicit inspectable telemetry for a domain/horizon."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS inspectable_depth_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    domain_key TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    domain_events_json TEXT NOT NULL,
                    depth_class TEXT,
                    inspectable_depth_json TEXT NOT NULL,
                    selected_event_id TEXT,
                    target_event_count INTEGER NOT NULL,
                    explicit_depth_event_count INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_inspectable_depth
                    ON inspectable_depth_evaluations(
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
            "source_capability": "CAP-115",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "2026-09-17 Architecture Refinement Addendum",
            "source_packet": "deep-domain telemetry",
            "source_semantic": "domain events",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/DepthModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "canonical_depth_order": [
                "FLOOR",
                "LIVE_FLOW",
                "TRACE_DIAGNOSTIC",
            ],
            "canonical_relation": "D_floor < D_live_flow < D_trace/diagnostic",
            "inspectable_depth_orthogonal_to_state_valence": True,
            "inspectable_depth_orthogonal_to_selection": True,
            "inspectable_depth_orthogonal_to_enactment": True,
            "deep_telemetry_equals_deep_selection": False,
            "high_information_volume_equals_high_positive_state": False,
            "diagnostic_depth_equals_action_frontier": False,
            "diagnostic_depth_equals_consent": False,
            "historical_depth_promoted_to_current": False,
            "missing_observation_interpreted_as_shallow_depth": False,
            "universal_numeric_depth_scale_invented_here": False,
            "source_native_depth_value_recalibrated": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_state_valence": False,
            "evaluation_mutates_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_frontier": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "transaction_147_state_valence_implemented_here": False,
            "transaction_148_selection_orthogonality_implemented_here": False,
            "transaction_149_enactment_orthogonality_implemented_here": False,
        }

    @classmethod
    def _normalize_event(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every domain event must be an object")
        event_id = cls._clean(raw.get("event_id"), 300)
        domain_key = cls._clean(raw.get("domain_key"), 160)
        horizon_kind = cls._clean(raw.get("horizon_kind"), 40).lower()
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        source_identity = cls._clean(raw.get("source_identity"), 300)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        depth_class = cls._clean(raw.get("depth_class"), 80).upper()
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(ERROR + ": horizon_kind must be current or historical")
        if not all(
            (
                event_id,
                domain_key,
                source_ref,
                source_tier,
                source_identity,
            )
        ):
            raise ValueError(
                ERROR
                + ": event_id, domain_key, horizon_kind, source_ref, "
                + "source_tier, and source_identity are required"
            )
        if depth_class and depth_class not in DEPTH_CLASS_ORDER:
            raise ValueError(
                ERROR
                + ": depth_class must be FLOOR, LIVE_FLOW, or TRACE_DIAGNOSTIC"
            )
        has_depth_value = "inspectable_depth" in raw and raw.get(
            "inspectable_depth"
        ) is not None
        if depth_class and not has_depth_value:
            raise ValueError(
                ERROR + ": depth_class requires explicit inspectable_depth"
            )
        if has_depth_value and not depth_class:
            raise ValueError(
                ERROR + ": inspectable_depth requires explicit depth_class"
            )
        inspectable_depth = raw.get("inspectable_depth") if has_depth_value else None
        if has_depth_value:
            _json(inspectable_depth)

        item = {
            "event_id": event_id,
            "domain_key": domain_key,
            "horizon_kind": horizon_kind,
            "observed_at": observed_at or None,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "depth_class": depth_class or None,
            "inspectable_depth": inspectable_depth,
            "telemetry_present": bool(raw.get("telemetry_present", True)),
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
    def _normalize_events(
        cls,
        events: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        if events is None:
            events = []
        if not isinstance(events, list):
            raise ValueError(ERROR + ": domain_events must be a list")
        by_id: dict[str, dict[str, Any]] = {}
        for raw in events:
            item = cls._normalize_event(raw)
            prior = by_id.get(item["event_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(ERROR + ": conflicting duplicate event_id")
                continue
            by_id[item["event_id"]] = item
        return sorted(
            by_id.values(),
            key=lambda item: (
                str(item.get("observed_at") or ""),
                item["domain_key"],
                item["horizon_kind"],
                item["event_id"],
            ),
        )

    @staticmethod
    def _project(
        events: list[dict[str, Any]],
        *,
        domain_key: str,
        horizon_kind: str,
    ) -> dict[str, Any]:
        target = [
            item
            for item in events
            if item["domain_key"] == domain_key
            and item["horizon_kind"] == horizon_kind
        ]
        explicit = [
            item
            for item in target
            if item["depth_class"] is not None
            and item["inspectable_depth"] is not None
        ]
        selected = None
        if explicit:
            selected = max(
                explicit,
                key=lambda item: (
                    DEPTH_CLASS_ORDER[item["depth_class"]],
                    str(item.get("observed_at") or ""),
                    item["event_id"],
                ),
            )
        return {
            "target_events": target,
            "explicit_depth_events": explicit,
            "selected_event": selected,
            "depth_class": (
                selected["depth_class"] if selected is not None else None
            ),
            "inspectable_depth": (
                selected["inspectable_depth"] if selected is not None else None
            ),
            "telemetry_event_count": sum(
                1 for item in target if item["telemetry_present"]
            ),
        }

    @staticmethod
    def _result(projected: dict[str, Any]) -> tuple[str, str]:
        if not projected["target_events"]:
            return "UNKNOWN_NO_DOMAIN_EVENTS", "UNKNOWN_NO_DATA"
        if not projected["explicit_depth_events"]:
            return "UNKNOWN_NO_INSPECTABLE_DEPTH", "UNKNOWN_NO_DATA"
        return "INSPECTABLE_DEPTH_RESOLVED", "STATE_RESOLVED"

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
        item["domain_events"] = json.loads(item.pop("domain_events_json"))
        item["inspectable_depth"] = json.loads(
            item.pop("inspectable_depth_json")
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
        domain_events: list[dict[str, Any]] | None = None,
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
        require_no_construction_depth_frontier(domain_key)
        require_no_floor_depth_frontier(domain_key)
        require_no_enacted_depth_frontier(domain_key)
        require_no_selected_depth_frontier(domain_key)
        require_no_selectable_depth_frontier(domain_key)
        require_no_flow_depth_frontier(domain_key)
        require_no_observable_depth_frontier(domain_key)
        if isinstance(domain_events, list):
            for raw in domain_events:
                require_no_construction_depth_frontier(provenance=raw)
                require_no_floor_depth_frontier(provenance=raw)
                require_no_enacted_depth_frontier(provenance=raw)
                require_no_selected_depth_frontier(provenance=raw)
                require_no_selectable_depth_frontier(provenance=raw)
                require_no_flow_depth_frontier(provenance=raw)
                require_no_observable_depth_frontier(provenance=raw)
        self.store.get_relation(relation_id)
        events = self._normalize_events(domain_events)
        projected = self._project(
            events,
            domain_key=domain_key,
            horizon_kind=horizon_kind,
        )
        selected = projected["selected_event"]
        selected_event_id = (
            selected["event_id"] if selected is not None else None
        )
        result_state, status = self._result(projected)
        source_manifest = {
            "domain_events": events,
            "target_events": projected["target_events"],
            "explicit_depth_events": projected["explicit_depth_events"],
            "selected_event": selected,
            "projection": {
                "semantic": "InspectableDepth",
                "domain_key": domain_key,
                "horizon_kind": horizon_kind,
                "depth_class": projected["depth_class"],
                "inspectable_depth": projected["inspectable_depth"],
                "selected_event_id": selected_event_id,
                "target_event_count": len(projected["target_events"]),
                "explicit_depth_event_count": len(
                    projected["explicit_depth_events"]
                ),
                "telemetry_event_count": projected["telemetry_event_count"],
                "depth_selection_rule": "deepest_explicit_canonical_class_then_latest",
                "canonical_depth_order": [
                    "FLOOR",
                    "LIVE_FLOW",
                    "TRACE_DIAGNOSTIC",
                ],
                "state_valence_inferred_from_depth": False,
                "positive_state_inferred_from_information_volume": False,
                "selection_inferred_from_depth": False,
                "formal_selection_inferred_from_depth": False,
                "enactment_inferred_from_depth": False,
                "consent_inferred_from_depth": False,
                "action_frontier_inferred_from_depth": False,
                "relationship_title_inferred_from_depth": False,
                "historical_depth_promoted_to_current": False,
                "missing_event_interpreted_as_shallow": False,
                "telemetry_count_inferred_as_depth": False,
                "source_diversity_inferred_as_depth": False,
                "vapor_density_inferred_as_depth": False,
                "floor_level_rewritten": False,
                "live_state_rewritten": False,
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
                "domain_events": events,
                "depth_class": projected["depth_class"],
                "inspectable_depth": projected["inspectable_depth"],
                "selected_event_id": selected_event_id,
                "target_event_count": len(projected["target_events"]),
                "explicit_depth_event_count": len(
                    projected["explicit_depth_events"]
                ),
                "result_state": result_state,
                "status": status,
                "source_manifest": source_manifest,
            }
        )
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM inspectable_depth_evaluations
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

        evaluation_id = "rel-inspectable-depth-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO inspectable_depth_evaluations(
                    evaluation_id,relation_id,domain_key,horizon_kind,
                    domain_events_json,depth_class,inspectable_depth_json,
                    selected_event_id,target_event_count,
                    explicit_depth_event_count,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    domain_key,
                    horizon_kind,
                    _json(events),
                    projected["depth_class"],
                    _json(projected["inspectable_depth"]),
                    selected_event_id,
                    len(projected["target_events"]),
                    len(projected["explicit_depth_events"]),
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
                SELECT * FROM inspectable_depth_evaluations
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
                SELECT * FROM inspectable_depth_evaluations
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
                SELECT * FROM inspectable_depth_evaluations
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
        events = source.get("domain_events")
        projection = source.get("projection")
        if not isinstance(events, list):
            errors.append("domain_events_manifest_not_list")
            events = []
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object")
            projection = {}

        try:
            expected_events = self._normalize_events(events)
        except ValueError:
            expected_events = []
            errors.append("domain_event_normalization_failed")
        if item["domain_events"] != expected_events:
            errors.append("domain_events_mismatch")

        projected = self._project(
            expected_events,
            domain_key=item["domain_key"],
            horizon_kind=item["horizon_kind"],
        )
        selected = projected["selected_event"]
        selected_id = selected["event_id"] if selected is not None else None
        expected_result, expected_status = self._result(projected)

        comparisons = {
            "depth_class": projected["depth_class"],
            "inspectable_depth": projected["inspectable_depth"],
            "selected_event_id": selected_id,
            "target_event_count": len(projected["target_events"]),
            "explicit_depth_event_count": len(
                projected["explicit_depth_events"]
            ),
        }
        for key, expected in comparisons.items():
            if item[key] != expected:
                errors.append(key + "_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if source.get("target_events") != projected["target_events"]:
            errors.append("target_events_mismatch")
        if source.get("explicit_depth_events") != projected[
            "explicit_depth_events"
        ]:
            errors.append("explicit_depth_events_mismatch")
        if source.get("selected_event") != selected:
            errors.append("selected_event_mismatch")

        expected_projection = {
            "semantic": "InspectableDepth",
            "domain_key": item["domain_key"],
            "horizon_kind": item["horizon_kind"],
            "depth_class": projected["depth_class"],
            "inspectable_depth": projected["inspectable_depth"],
            "selected_event_id": selected_id,
            "target_event_count": len(projected["target_events"]),
            "explicit_depth_event_count": len(
                projected["explicit_depth_events"]
            ),
            "telemetry_event_count": projected["telemetry_event_count"],
            "canonical_depth_order": [
                "FLOOR",
                "LIVE_FLOW",
                "TRACE_DIAGNOSTIC",
            ],
        }
        for key, expected in expected_projection.items():
            if projection.get(key) != expected:
                errors.append(key + "_projection_mismatch")

        for key in (
            "state_valence_inferred_from_depth",
            "positive_state_inferred_from_information_volume",
            "selection_inferred_from_depth",
            "formal_selection_inferred_from_depth",
            "enactment_inferred_from_depth",
            "consent_inferred_from_depth",
            "action_frontier_inferred_from_depth",
            "relationship_title_inferred_from_depth",
            "historical_depth_promoted_to_current",
            "missing_event_interpreted_as_shallow",
            "telemetry_count_inferred_as_depth",
            "source_diversity_inferred_as_depth",
            "vapor_density_inferred_as_depth",
            "floor_level_rewritten",
            "live_state_rewritten",
            "frontier_rewritten",
            "gate_state_rewritten",
            "relationship_state_rewritten",
        ):
            if projection.get(key) is not False:
                errors.append(key + "_claim")
        if (
            projection.get("depth_selection_rule")
            != "deepest_explicit_canonical_class_then_latest"
        ):
            errors.append("depth_selection_rule_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            {
                "relation_id": item["relation_id"],
                "domain_key": item["domain_key"],
                "horizon_kind": item["horizon_kind"],
                "domain_events": item["domain_events"],
                "depth_class": item["depth_class"],
                "inspectable_depth": item["inspectable_depth"],
                "selected_event_id": item["selected_event_id"],
                "target_event_count": item["target_event_count"],
                "explicit_depth_event_count": item[
                    "explicit_depth_event_count"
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
    "DEPTH_CLASS_ORDER",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "InspectableDepthEngine",
]
