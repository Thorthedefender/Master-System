"""CAP-252 Thor growth processing loop.

Recovered source contract:
Detect/Orient -> Investigate/Understand -> Model/Classify ->
Adapt/Choose/Act -> Integrate -> Regulate/Refactor.

The loop is Thor-side growth processing. It preserves source-backed stage
outputs and ordering, exposes missing/partial stages instead of fabricating
them, and never uses the loop itself to move counterpart/relationship state,
consent, independent gates, or calibration.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-THOR-GROWTH-PROCESS-LOOP-1.0"
ERROR = "MSC-THOR-GROWTH-PROCESS-001"

PROCESS_STAGES = [
    "DETECT_ORIENT",
    "INVESTIGATE_UNDERSTAND",
    "MODEL_CLASSIFY",
    "ADAPT_CHOOSE_ACT",
    "INTEGRATE",
    "REGULATE_REFACTOR",
]
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3", "derived"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ThorGrowthProcessingLoopEngine:
    """Persist source-bounded Thor growth-process loop receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS thor_growth_process_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    process_id TEXT NOT NULL,
                    process_name TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    next_required_stage TEXT,
                    observed_stage_count INTEGER NOT NULL,
                    missing_stage_count INTEGER NOT NULL,
                    live_stage_record_count INTEGER NOT NULL,
                    historical_stage_record_count INTEGER NOT NULL,
                    contradiction_count INTEGER NOT NULL,
                    stressor_json TEXT NOT NULL,
                    stage_records_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_thor_growth_process_scope
                    ON thor_growth_process_evaluations(
                        relation_id,process_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _normalize_stressor(cls, raw: Any) -> dict[str, Any]:
        if raw is None:
            raw = {"source_available": False}
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": stressor must be an object")
        available = raw.get("source_available")
        if not isinstance(available, bool):
            raise ValueError(
                ERROR + ": stressor source_available must be boolean"
            )
        if not available:
            return {
                "source_available": False,
                "stressor_id": None,
                "summary": None,
                "source_ref": (
                    cls._clean(raw.get("source_ref"), 2000) or None
                ),
                "source_tier": None,
                "source_horizon": None,
                "observed_at": None,
                "historical": False,
                "contradictory": False,
            }

        stressor_id = cls._clean(raw.get("stressor_id"), 300)
        summary = cls._clean(raw.get("summary"), 6000)
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)

        if not all(
            (
                stressor_id,
                summary,
                source_ref,
                source_horizon,
                observed_at,
            )
        ):
            raise ValueError(
                ERROR
                + ": stressor identity/provenance fields are required"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": stressor source_tier is unsupported")
        if not isinstance(historical, bool):
            raise ValueError(
                ERROR + ": stressor historical must be boolean"
            )
        if not isinstance(contradictory, bool):
            raise ValueError(
                ERROR + ": stressor contradictory must be boolean"
            )

        return {
            "source_available": True,
            "stressor_id": stressor_id,
            "summary": summary,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    @classmethod
    def _normalize_stage_record(
        cls,
        raw: Any,
        index: int,
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                ERROR + f": stage record {index} must be an object"
            )
        record_id = cls._clean(raw.get("record_id"), 300)
        stage = cls._clean(raw.get("stage"), 80).upper()
        output_summary = cls._clean(
            raw.get("output_summary"),
            6000,
        )
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)

        if not all(
            (
                record_id,
                stage,
                output_summary,
                source_ref,
                source_horizon,
                observed_at,
            )
        ):
            raise ValueError(
                ERROR
                + f": stage record {index} identity/provenance fields "
                + "are required"
            )
        if stage not in PROCESS_STAGES:
            raise ValueError(
                ERROR + f": stage record {index} stage is unsupported"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(
                ERROR
                + f": stage record {index} source_tier is unsupported"
            )
        if not isinstance(historical, bool):
            raise ValueError(
                ERROR
                + f": stage record {index} historical must be boolean"
            )
        if not isinstance(contradictory, bool):
            raise ValueError(
                ERROR
                + f": stage record {index} contradictory must be boolean"
            )

        return {
            "record_id": record_id,
            "stage": stage,
            "output_summary": output_summary,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    @classmethod
    def _normalize_stage_records(
        cls,
        raw: Any,
    ) -> list[dict[str, Any]]:
        if raw is None:
            raw = []
        if not isinstance(raw, list):
            raise ValueError(ERROR + ": stage_records must be a list")
        normalized = [
            cls._normalize_stage_record(item, index)
            for index, item in enumerate(raw)
        ]
        by_id: dict[str, dict[str, Any]] = {}
        for item in normalized:
            prior = by_id.get(item["record_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(
                        ERROR + ": conflicting duplicate record_id"
                    )
                continue
            by_id[item["record_id"]] = item
        return sorted(
            by_id.values(),
            key=lambda item: (
                item["observed_at"],
                PROCESS_STAGES.index(item["stage"]),
                item["record_id"],
            ),
        )

    @classmethod
    def _effective_live_stages(
        cls,
        records: list[dict[str, Any]],
    ) -> tuple[dict[str, dict[str, Any]], list[str]]:
        live = [
            item
            for item in records
            if not item["historical"]
        ]
        effective: dict[str, dict[str, Any]] = {}
        same_horizon_conflicts: list[str] = []
        for stage in PROCESS_STAGES:
            candidates = [
                item for item in live
                if item["stage"] == stage
            ]
            if not candidates:
                continue
            latest_at = max(
                item["observed_at"] for item in candidates
            )
            latest = [
                item for item in candidates
                if item["observed_at"] == latest_at
            ]
            signatures = {
                (
                    item["output_summary"],
                    item["source_ref"],
                    item["source_tier"],
                )
                for item in latest
            }
            if len(signatures) > 1:
                same_horizon_conflicts.append(stage)
                continue
            effective[stage] = sorted(
                latest,
                key=lambda item: item["record_id"],
            )[0]
        return effective, same_horizon_conflicts

    @classmethod
    def _decision(
        cls,
        stressor: dict[str, Any],
        records: list[dict[str, Any]],
    ) -> dict[str, Any]:
        live_records = [
            item for item in records
            if not item["historical"]
        ]
        historical_records = [
            item for item in records
            if item["historical"]
        ]
        effective, same_horizon_conflicts = (
            cls._effective_live_stages(records)
        )
        explicit_contradictions = [
            item
            for item in live_records
            if item["contradictory"]
        ]

        stage_outputs: list[dict[str, Any]] = []
        observed_stages: list[str] = []
        missing_stages: list[str] = []
        for stage in PROCESS_STAGES:
            record = effective.get(stage)
            if record is None:
                missing_stages.append(stage)
                stage_outputs.append(
                    {
                        "stage": stage,
                        "stage_state": "MISSING",
                        "source_record": None,
                    }
                )
            else:
                observed_stages.append(stage)
                stage_outputs.append(
                    {
                        "stage": stage,
                        "stage_state": "OBSERVED",
                        "source_record": record,
                    }
                )

        observed_indexes = [
            PROCESS_STAGES.index(stage)
            for stage in observed_stages
        ]
        missing_indexes = [
            PROCESS_STAGES.index(stage)
            for stage in missing_stages
        ]
        out_of_order_observation = (
            bool(observed_indexes)
            and bool(missing_indexes)
            and max(observed_indexes) > min(missing_indexes)
        )

        if not stressor["source_available"]:
            result_state = "UNKNOWN_NO_GROWTH_PROCESS_STRESSOR"
            status = "UNKNOWN_NO_DATA"
            next_required_stage = PROCESS_STAGES[0]
        elif stressor["historical"]:
            result_state = "HISTORICAL_GROWTH_PROCESS_RECEIPT_ONLY"
            status = "HISTORICAL_ONLY"
            next_required_stage = None
        elif (
            stressor["contradictory"]
            or explicit_contradictions
            or same_horizon_conflicts
        ):
            result_state = "CONTRADICTORY_GROWTH_PROCESS_SOURCE"
            status = "CONTRADICTION_PRESERVED"
            next_required_stage = None
        elif not missing_stages:
            result_state = "THOR_GROWTH_PROCESS_LOOP_COMPLETE"
            status = "COMPLETE"
            next_required_stage = None
        else:
            result_state = "THOR_GROWTH_PROCESS_LOOP_IN_PROGRESS"
            status = "PARTIAL"
            next_required_stage = missing_stages[0]

        return {
            "result_state": result_state,
            "status": status,
            "process_order": list(PROCESS_STAGES),
            "stage_outputs": stage_outputs,
            "observed_stages": observed_stages,
            "missing_stages": missing_stages,
            "next_required_stage": next_required_stage,
            "live_stage_records": live_records,
            "historical_stage_records": historical_records,
            "same_horizon_conflict_stages": same_horizon_conflicts,
            "explicit_contradictory_stage_record_ids": [
                item["record_id"]
                for item in explicit_contradictions
            ],
            "out_of_order_observation": out_of_order_observation,
        }

    @classmethod
    def _result(
        cls,
        decision: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "process_order": decision["process_order"],
            "stage_outputs": decision["stage_outputs"],
            "observed_stages": decision["observed_stages"],
            "missing_stages": decision["missing_stages"],
            "next_required_stage": decision["next_required_stage"],
            "same_horizon_conflict_stages": decision[
                "same_horizon_conflict_stages"
            ],
            "explicit_contradictory_stage_record_ids": decision[
                "explicit_contradictory_stage_record_ids"
            ],
            "out_of_order_observation": decision[
                "out_of_order_observation"
            ],
            "missing_stage_output_fabricated": False,
            "stage_order_rewritten": False,
            "adapt_choose_act_executes_behavior": False,
            "process_output_is_counterpart_evidence": False,
            "counterpart_state_inferred": False,
            "counterpart_state_mutated": False,
            "relationship_state_mutated": False,
            "relationship_wall_mutated": False,
            "selection_or_enactment_inferred": False,
            "consent_mutated": False,
            "independent_gates_mutated": False,
            "calibration_mutated": False,
            "raw_evidence_mutated": False,
            "automatic_behavior_executed": False,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-252",
            "audit_unit": "LT-AUDIT-MIG-252",
            "source_status": "CURRENT",
            "source_discovery_state":
                "EXPLICIT-CONVERSATION-DERIVED",
            "source_evidence": [
                "Growth_Repair_Conversation_Supplement_2026-09-27"
            ],
            "work_type": "LEARNING LOOP",
            "owner": "Thor Engine/Growth Process",
            "foundation_transactions": [12],
            "migration_destination":
                "MSC Thor/Growth Learning",
            "authority": "THOR_SIDE_ONLY",
            "process_order": list(PROCESS_STAGES),
            "process_order_is_fixed": True,
            "missing_stage_is_not_synthesized": True,
            "contradictions_preserved": True,
            "historical_state_self_promotes_live": False,
            "thor_state_equals_counterpart_state": False,
            "process_moves_relationship_state": False,
            "process_moves_relationship_wall": False,
            "process_redefines_selection_or_enactment": False,
            "process_redefines_consent": False,
            "process_redefines_independent_gates": False,
            "process_recalibrates_relationship_model": False,
            "adapt_choose_act_stage_executes_behavior_here": False,
            "cap_164_regulation_state_recomputed_here": False,
            "cap_168_skill_state_recomputed_here": False,
            "cap_170_candidate_generation_recomputed_here": False,
            "cap_187_do_not_chase_recomputed_here": False,
            "cap_251_readiness_recomputed_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["stressor"] = json.loads(item.pop("stressor_json"))
        item["stage_records"] = json.loads(
            item.pop("stage_records_json")
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Thor Engine/Growth Process"
        item["counterpart_state_mutated"] = False
        item["relationship_state_mutated"] = False
        item["relationship_wall_mutated"] = False
        item["consent_mutated"] = False
        item["independent_gates_mutated"] = False
        item["calibration_mutated"] = False
        item["raw_evidence_mutated"] = False
        item["automatic_behavior_executed"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        process_id: str,
        process_name: str,
        state_horizon: str,
        stressor: dict[str, Any] | None = None,
        stage_records: list[dict[str, Any]] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        process_id = self._clean(process_id, 300)
        process_name = self._clean(process_name, 600)
        state_horizon = self._clean(state_horizon, 120)
        if not all(
            (
                relation_id,
                process_id,
                process_name,
                state_horizon,
            )
        ):
            raise ValueError(
                ERROR
                + ": relation_id, process_id, process_name, "
                + "and state_horizon are required"
            )
        self.store.get_relation(relation_id)

        normalized_stressor = self._normalize_stressor(stressor)
        normalized_records = self._normalize_stage_records(
            stage_records
        )
        decision = self._decision(
            normalized_stressor,
            normalized_records,
        )
        result = self._result(decision)
        metadata = self._metadata()
        source_manifest = {
            "relation_id": relation_id,
            "process_id": process_id,
            "process_name": process_name,
            "state_horizon": state_horizon,
            "stressor": normalized_stressor,
            "stage_records": normalized_records,
            "source_contract": {
                "ordered_growth_process": list(PROCESS_STAGES),
                "missing_stage_is_not_synthesized": True,
                "contradictions_preserved": True,
                "historical_state_self_promotes_live": False,
                "thor_process_is_not_counterpart_state": True,
                "process_cannot_move_relationship_wall": True,
                "process_cannot_redefine_consent": True,
                "process_cannot_redefine_independent_gates": True,
                "adapt_choose_act_is_not_automatic_execution": True,
            },
        }
        source_hash = _sha(
            {
                "source_manifest": source_manifest,
                "result": result,
            }
        )
        fingerprint = _sha(
            {
                "source_manifest_sha256": source_hash,
                "metadata": metadata,
            }
        )

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM thor_growth_process_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(
                item["evaluation_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing evaluation failed verification"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "thor-growth-process-" + uuid.uuid4().hex
        now = _now()
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO thor_growth_process_evaluations(
                    evaluation_id,relation_id,process_id,process_name,
                    state_horizon,result_state,status,next_required_stage,
                    observed_stage_count,missing_stage_count,
                    live_stage_record_count,historical_stage_record_count,
                    contradiction_count,stressor_json,stage_records_json,
                    result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    process_id,
                    process_name,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    decision["next_required_stage"],
                    len(decision["observed_stages"]),
                    len(decision["missing_stages"]),
                    len(decision["live_stage_records"]),
                    len(decision["historical_stage_records"]),
                    (
                        len(
                            decision[
                                "same_horizon_conflict_stages"
                            ]
                        )
                        + len(
                            decision[
                                "explicit_contradictory_stage_record_ids"
                            ]
                        )
                        + (
                            1
                            if normalized_stressor[
                                "source_available"
                            ]
                            and normalized_stressor[
                                "contradictory"
                            ]
                            else 0
                        )
                    ),
                    _json(normalized_stressor),
                    _json(normalized_records),
                    _json(result),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    now,
                ),
            )
            row = con.execute(
                """
                SELECT * FROM thor_growth_process_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()

        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        if not item["verification"]["ok"]:
            raise RuntimeError(
                ERROR + ": persisted evaluation failed verification"
            )
        item["deduplicated"] = False
        return item

    def verify_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        if not evaluation_id:
            raise ValueError(ERROR + ": evaluation_id is required")
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM thor_growth_process_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        manifest = item["source_manifest"]
        expected_decision = self._decision(
            manifest["stressor"],
            manifest["stage_records"],
        )
        expected_result = self._result(expected_decision)
        expected_hash = _sha(
            {
                "source_manifest": manifest,
                "result": item["result"],
            }
        )
        expected_fingerprint = _sha(
            {
                "source_manifest_sha256": expected_hash,
                "metadata": item["metadata"],
            }
        )
        errors: list[str] = []
        for key in (
            "relation_id",
            "process_id",
            "process_name",
            "state_horizon",
        ):
            if manifest.get(key) != item.get(key):
                errors.append(key + "_mismatch")
        expected_contradiction_count = (
            len(expected_decision["same_horizon_conflict_stages"])
            + len(
                expected_decision[
                    "explicit_contradictory_stage_record_ids"
                ]
            )
            + (
                1
                if manifest["stressor"]["source_available"]
                and manifest["stressor"]["contradictory"]
                else 0
            )
        )
        expected_fields = {
            "result_state": expected_decision["result_state"],
            "status": expected_decision["status"],
            "next_required_stage": expected_decision[
                "next_required_stage"
            ],
            "observed_stage_count": len(
                expected_decision["observed_stages"]
            ),
            "missing_stage_count": len(
                expected_decision["missing_stages"]
            ),
            "live_stage_record_count": len(
                expected_decision["live_stage_records"]
            ),
            "historical_stage_record_count": len(
                expected_decision["historical_stage_records"]
            ),
            "contradiction_count": expected_contradiction_count,
        }
        for key, value in expected_fields.items():
            if item.get(key) != value:
                errors.append(key + "_mismatch")
        if item["result"] != expected_result:
            errors.append("result_payload_mismatch")
        if item["stressor"] != manifest["stressor"]:
            errors.append("stressor_manifest_mismatch")
        if item["stage_records"] != manifest["stage_records"]:
            errors.append("stage_records_manifest_mismatch")
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("source_manifest_sha256_mismatch")
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("evaluation_fingerprint_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("metadata_contract_mismatch")

        return {
            "ok": not errors,
            "evaluation_id": evaluation_id,
            "schema": SCHEMA,
            "errors": sorted(set(errors)),
        }

    def latest_evaluation(
        self,
        relation_id: str,
        *,
        process_id: str | None = None,
    ) -> dict[str, Any] | None:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        params: list[Any] = [relation_id]
        where = ["relation_id=?"]
        if process_id:
            where.append("process_id=?")
            params.append(self._clean(process_id, 300))
        sql = (
            "SELECT * FROM thor_growth_process_evaluations WHERE "
            + " AND ".join(where)
            + " ORDER BY created_at DESC,evaluation_id DESC LIMIT 1"
        )
        with self.store.connect() as con:
            row = con.execute(sql, params).fetchone()
        return self._item(row) if row is not None else None

    def list_evaluations(
        self,
        relation_id: str,
        *,
        process_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        params: list[Any] = [relation_id]
        where = ["relation_id=?"]
        if process_id:
            where.append("process_id=?")
            params.append(self._clean(process_id, 300))
        params.append(limit)
        sql = (
            "SELECT * FROM thor_growth_process_evaluations WHERE "
            + " AND ".join(where)
            + " ORDER BY created_at DESC,evaluation_id DESC LIMIT ?"
        )
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]
