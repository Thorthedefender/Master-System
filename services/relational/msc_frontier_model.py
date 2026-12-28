"""CAP-113 Frontier model.

The frontier is the current source-supported maximum for one explicit R/S
action lane. Receive, expressive/self-generated, reciprocity, topic-receive,
historical maxima, inspectable adjacency, selection, enactment, and consent are
not interchangeable. This engine projects explicit frontier records without
promoting inspectable-only or historical states into the current supported max.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from services.ingest.msc_source_tier import (
    require_no_flow_depth_frontier, require_no_selectable_depth_frontier,
    require_no_selected_depth_frontier, require_no_enacted_depth_frontier,
    require_no_floor_depth_frontier, require_no_construction_depth_frontier,
)


SCHEMA = "MSC-FRONTIER-MODEL-1.0"
ERROR = "MSC-RC-FRONTIER-MODEL-001"
PRIMARY_AUTHORITY_LAW = "AUTH-010"
AUTHORITY_LAWS = (
    "AUTH-001",
    "AUTH-002",
    "AUTH-003",
    "AUTH-009",
    "AUTH-010",
    "AUTH-011",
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
    "AUTH-036",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
)
RUNG_RE = re.compile(r"^([RS])(10|[0-9])$")


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class FrontierModelEngine:
    """Project the explicit current supported maximum for one frontier lane."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS frontier_model_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    domain_key TEXT NOT NULL,
                    frontier_lane TEXT NOT NULL,
                    frontier_records_json TEXT NOT NULL,
                    current_supported_max_json TEXT NOT NULL,
                    selected_record_id TEXT,
                    current_inspectable_max_json TEXT NOT NULL,
                    historical_demonstrated_max_json TEXT NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_frontier_model
                    ON frontier_model_evaluations(
                        relation_id,domain_key,frontier_lane,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-113",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "R/S Wall + conversation rules",
            "source_packet": "packet/status",
            "source_semantic": "current supported max",
            "work_type": "STATE MODEL",
            "owner": "RelationshipState/Frontier",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "frontier_is_lane_specific": True,
            "current_frontier_distinct_from_historical_max": True,
            "receive_frontier_distinct_from_expressive_frontier": True,
            "receive_frontier_distinct_from_same_code_reciprocity": True,
            "topic_receive_distinct_from_partner_selection": True,
            "inspectable_adjacent_distinct_from_current_supported": True,
            "current_supported_distinct_from_formally_installed": True,
            "higher_rung_does_not_imply_other_lane_support": True,
            "historical_max_does_not_raise_current_frontier": True,
            "simulation_output_does_not_raise_current_frontier": True,
            "frontier_does_not_create_consent": True,
            "frontier_does_not_create_selection": True,
            "frontier_does_not_create_enactment": True,
            "frontier_does_not_create_relationship_title": True,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_floor_level": False,
            "evaluation_mutates_floor_confidence": False,
            "evaluation_mutates_settlement_density": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_enactment": False,
            "transaction_145_vapor_field_implemented_here": False,
        }

    @classmethod
    def _parse_rung(cls, value: Any, domain_key: str) -> tuple[str, int]:
        rung = cls._clean(value, 8).upper()
        match = RUNG_RE.fullmatch(rung)
        if match is None:
            raise ValueError(ERROR + ": rung must be R0..R10 or S0..S10")
        if match.group(1) != domain_key:
            raise ValueError(ERROR + ": rung domain must match domain_key")
        return rung, int(match.group(2))

    @classmethod
    def _normalize_record(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every frontier record must be an object")
        record_id = cls._clean(raw.get("record_id"), 300)
        domain_key = cls._clean(raw.get("domain_key"), 8).upper()
        frontier_lane = cls._clean(raw.get("frontier_lane"), 120).lower()
        horizon_kind = cls._clean(raw.get("horizon_kind"), 40).lower()
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        support_state = cls._clean(raw.get("support_state"), 300)
        if domain_key not in {"R", "S"}:
            raise ValueError(ERROR + ": domain_key must be R or S")
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(ERROR + ": horizon_kind must be current or historical")
        if not all(
            (
                record_id,
                frontier_lane,
                source_ref,
                source_tier,
                support_state,
            )
        ):
            raise ValueError(
                ERROR
                + ": record_id, frontier_lane, support_state, source_ref, "
                + "and source_tier are required"
            )
        rung, rung_index = cls._parse_rung(raw.get("rung"), domain_key)

        current_supported = raw.get("current_supported")
        formally_installed = raw.get("formally_installed")
        inspectable_only = raw.get("inspectable_only")
        historically_demonstrated = raw.get("historically_demonstrated")
        for name, value in (
            ("current_supported", current_supported),
            ("formally_installed", formally_installed),
            ("inspectable_only", inspectable_only),
            ("historically_demonstrated", historically_demonstrated),
        ):
            if not isinstance(value, bool):
                raise ValueError(ERROR + f": {name} must be boolean")

        if current_supported and horizon_kind != "current":
            raise ValueError(
                ERROR + ": current_supported record must use current horizon"
            )
        if formally_installed and not current_supported:
            raise ValueError(
                ERROR + ": formally_installed requires current_supported"
            )
        if inspectable_only and current_supported:
            raise ValueError(
                ERROR + ": inspectable_only cannot be current_supported"
            )
        if historically_demonstrated and horizon_kind != "historical":
            raise ValueError(
                ERROR
                + ": historically_demonstrated record must use historical horizon"
            )

        return {
            "record_id": record_id,
            "domain_key": domain_key,
            "frontier_lane": frontier_lane,
            "rung": rung,
            "rung_index": rung_index,
            "horizon_kind": horizon_kind,
            "support_state": support_state,
            "current_supported": current_supported,
            "formally_installed": formally_installed,
            "inspectable_only": inspectable_only,
            "historically_demonstrated": historically_demonstrated,
            "observed_at": observed_at or None,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "note": cls._clean(raw.get("note"), 4000),
            "metadata": (
                dict(raw.get("metadata"))
                if isinstance(raw.get("metadata"), dict)
                else {}
            ),
        }

    @classmethod
    def _normalize_records(
        cls,
        records: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        if records is None:
            records = []
        if not isinstance(records, list):
            raise ValueError(ERROR + ": frontier_records must be a list")
        by_id: dict[str, dict[str, Any]] = {}
        for raw in records:
            item = cls._normalize_record(raw)
            prior = by_id.get(item["record_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(ERROR + ": conflicting duplicate record_id")
                continue
            by_id[item["record_id"]] = item
        return sorted(
            by_id.values(),
            key=lambda item: (
                str(item.get("observed_at") or ""),
                item["domain_key"],
                item["frontier_lane"],
                item["rung_index"],
                item["record_id"],
            ),
        )

    @staticmethod
    def _highest(records: list[dict[str, Any]]) -> dict[str, Any] | None:
        if not records:
            return None
        return max(
            records,
            key=lambda item: (
                item["rung_index"],
                str(item.get("observed_at") or ""),
                item["record_id"],
            ),
        )

    @classmethod
    def _project(
        cls,
        records: list[dict[str, Any]],
        *,
        domain_key: str,
        frontier_lane: str,
    ) -> dict[str, Any]:
        lane_records = [
            item
            for item in records
            if item["domain_key"] == domain_key
            and item["frontier_lane"] == frontier_lane
        ]
        current_supported_records = [
            item
            for item in lane_records
            if item["horizon_kind"] == "current"
            and item["current_supported"]
            and not item["inspectable_only"]
        ]
        inspectable_records = [
            item
            for item in lane_records
            if item["horizon_kind"] == "current"
            and item["inspectable_only"]
            and not item["current_supported"]
        ]
        historical_records = [
            item
            for item in lane_records
            if item["horizon_kind"] == "historical"
            and item["historically_demonstrated"]
        ]
        selected = cls._highest(current_supported_records)
        inspectable = cls._highest(inspectable_records)
        historical = cls._highest(historical_records)
        return {
            "lane_records": lane_records,
            "current_supported_records": current_supported_records,
            "inspectable_records": inspectable_records,
            "historical_records": historical_records,
            "selected_record": selected,
            "current_supported_max": (
                selected["rung"] if selected is not None else None
            ),
            "current_inspectable_max": (
                inspectable["rung"] if inspectable is not None else None
            ),
            "historical_demonstrated_max": (
                historical["rung"] if historical is not None else None
            ),
        }

    @staticmethod
    def _result(projected: dict[str, Any]) -> tuple[str, str]:
        if projected["selected_record"] is None:
            return "UNKNOWN_NO_CURRENT_SUPPORTED_FRONTIER", "UNKNOWN_NO_DATA"
        return "FRONTIER_MODEL_RESOLVED", "STATE_RESOLVED"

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
        item["frontier_records"] = json.loads(
            item.pop("frontier_records_json")
        )
        item["current_supported_max"] = json.loads(
            item.pop("current_supported_max_json")
        )
        item["current_inspectable_max"] = json.loads(
            item.pop("current_inspectable_max_json")
        )
        item["historical_demonstrated_max"] = json.loads(
            item.pop("historical_demonstrated_max_json")
        )
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/Frontier"
        item["relationship_state_mutated"] = False
        item["gate_state_mutated"] = False
        item["consent_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        domain_key: str,
        frontier_lane: str,
        frontier_records: list[dict[str, Any]] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        domain_key = self._clean(domain_key, 8).upper()
        frontier_lane = self._clean(frontier_lane, 120).lower()
        if not relation_id or domain_key not in {"R", "S"} or not frontier_lane:
            raise ValueError(
                ERROR + ": relation_id, R|S domain_key, and frontier_lane are required"
            )
        require_no_construction_depth_frontier(frontier_lane)
        require_no_floor_depth_frontier(frontier_lane)
        require_no_enacted_depth_frontier(frontier_lane)
        require_no_selected_depth_frontier(frontier_lane)
        require_no_selectable_depth_frontier(frontier_lane)
        require_no_flow_depth_frontier(frontier_lane)
        if isinstance(frontier_records, list):
            for raw in frontier_records:
                require_no_construction_depth_frontier(provenance=raw)
                require_no_floor_depth_frontier(provenance=raw)
                require_no_enacted_depth_frontier(provenance=raw)
                require_no_selected_depth_frontier(provenance=raw)
                require_no_selectable_depth_frontier(provenance=raw)
                require_no_flow_depth_frontier(provenance=raw)
        self.store.get_relation(relation_id)
        records = self._normalize_records(frontier_records)
        projected = self._project(
            records,
            domain_key=domain_key,
            frontier_lane=frontier_lane,
        )
        selected = projected["selected_record"]
        selected_record_id = (
            selected["record_id"] if selected is not None else None
        )
        result_state, status = self._result(projected)
        source_manifest = {
            "frontier_records": records,
            "lane_records": projected["lane_records"],
            "current_supported_records": projected[
                "current_supported_records"
            ],
            "inspectable_records": projected["inspectable_records"],
            "historical_records": projected["historical_records"],
            "selected_record": selected,
            "projection": {
                "semantic": "Frontier model",
                "domain_key": domain_key,
                "frontier_lane": frontier_lane,
                "current_supported_max": projected["current_supported_max"],
                "selected_record_id": selected_record_id,
                "current_inspectable_max": projected[
                    "current_inspectable_max"
                ],
                "historical_demonstrated_max": projected[
                    "historical_demonstrated_max"
                ],
                "selection_rule": "highest_explicit_current_supported_same_lane",
                "historical_max_eligible_for_current_frontier": False,
                "inspectable_only_eligible_for_current_frontier": False,
                "cross_lane_record_eligible_for_current_frontier": False,
                "receive_implies_same_code_reciprocity": False,
                "receive_implies_expressive_initiation": False,
                "topic_receive_implies_partner_selection": False,
                "higher_rung_implies_lower_or_other_lane_state": False,
                "simulation_output_used_as_evidence": False,
                "consent_frontier_inferred": False,
                "formal_selection_inferred": False,
                "enactment_inferred": False,
                "relationship_title_inferred": False,
                "floor_level_movement_applied": False,
                "floor_confidence_movement_applied": False,
                "settlement_density_movement_applied": False,
                "gate_state_rewritten": False,
                "relationship_state_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(
            {
                "relation_id": relation_id,
                "domain_key": domain_key,
                "frontier_lane": frontier_lane,
                "frontier_records": records,
                "current_supported_max": projected["current_supported_max"],
                "selected_record_id": selected_record_id,
                "current_inspectable_max": projected[
                    "current_inspectable_max"
                ],
                "historical_demonstrated_max": projected[
                    "historical_demonstrated_max"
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
                SELECT * FROM frontier_model_evaluations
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

        evaluation_id = "rel-frontier-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO frontier_model_evaluations(
                    evaluation_id,relation_id,domain_key,frontier_lane,
                    frontier_records_json,current_supported_max_json,
                    selected_record_id,current_inspectable_max_json,
                    historical_demonstrated_max_json,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    domain_key,
                    frontier_lane,
                    _json(records),
                    _json(projected["current_supported_max"]),
                    selected_record_id,
                    _json(projected["current_inspectable_max"]),
                    _json(projected["historical_demonstrated_max"]),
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
                SELECT * FROM frontier_model_evaluations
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
                SELECT * FROM frontier_model_evaluations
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
                SELECT * FROM frontier_model_evaluations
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
        records = source.get("frontier_records")
        projection = source.get("projection")
        if not isinstance(records, list):
            errors.append("frontier_records_manifest_not_list")
            records = []
        if not isinstance(projection, dict):
            errors.append("projection_manifest_not_object")
            projection = {}

        try:
            expected_records = self._normalize_records(records)
        except ValueError:
            expected_records = []
            errors.append("frontier_record_normalization_failed")
        if item["frontier_records"] != expected_records:
            errors.append("frontier_records_mismatch")

        projected = self._project(
            expected_records,
            domain_key=item["domain_key"],
            frontier_lane=item["frontier_lane"],
        )
        selected = projected["selected_record"]
        selected_id = selected["record_id"] if selected is not None else None
        expected_result, expected_status = self._result(projected)

        comparisons = {
            "current_supported_max": projected["current_supported_max"],
            "selected_record_id": selected_id,
            "current_inspectable_max": projected["current_inspectable_max"],
            "historical_demonstrated_max": projected[
                "historical_demonstrated_max"
            ],
        }
        for key, expected in comparisons.items():
            if item[key] != expected:
                errors.append(key + "_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if source.get("lane_records") != projected["lane_records"]:
            errors.append("lane_records_mismatch")
        if source.get("current_supported_records") != projected[
            "current_supported_records"
        ]:
            errors.append("current_supported_records_mismatch")
        if source.get("inspectable_records") != projected[
            "inspectable_records"
        ]:
            errors.append("inspectable_records_mismatch")
        if source.get("historical_records") != projected[
            "historical_records"
        ]:
            errors.append("historical_records_mismatch")
        if source.get("selected_record") != selected:
            errors.append("selected_record_mismatch")

        expected_projection = {
            "semantic": "Frontier model",
            "domain_key": item["domain_key"],
            "frontier_lane": item["frontier_lane"],
            "current_supported_max": projected["current_supported_max"],
            "selected_record_id": selected_id,
            "current_inspectable_max": projected[
                "current_inspectable_max"
            ],
            "historical_demonstrated_max": projected[
                "historical_demonstrated_max"
            ],
        }
        for key, expected in expected_projection.items():
            if projection.get(key) != expected:
                errors.append(key + "_projection_mismatch")

        for key in (
            "historical_max_eligible_for_current_frontier",
            "inspectable_only_eligible_for_current_frontier",
            "cross_lane_record_eligible_for_current_frontier",
            "receive_implies_same_code_reciprocity",
            "receive_implies_expressive_initiation",
            "topic_receive_implies_partner_selection",
            "higher_rung_implies_lower_or_other_lane_state",
            "simulation_output_used_as_evidence",
            "consent_frontier_inferred",
            "formal_selection_inferred",
            "enactment_inferred",
            "relationship_title_inferred",
            "floor_level_movement_applied",
            "floor_confidence_movement_applied",
            "settlement_density_movement_applied",
            "gate_state_rewritten",
            "relationship_state_rewritten",
        ):
            if projection.get(key) is not False:
                errors.append(key + "_claim")
        if (
            projection.get("selection_rule")
            != "highest_explicit_current_supported_same_lane"
        ):
            errors.append("selection_rule_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            {
                "relation_id": item["relation_id"],
                "domain_key": item["domain_key"],
                "frontier_lane": item["frontier_lane"],
                "frontier_records": item["frontier_records"],
                "current_supported_max": item["current_supported_max"],
                "selected_record_id": item["selected_record_id"],
                "current_inspectable_max": item["current_inspectable_max"],
                "historical_demonstrated_max": item[
                    "historical_demonstrated_max"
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
            "gate_state_mutated": False,
            "consent_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "FrontierModelEngine",
]
