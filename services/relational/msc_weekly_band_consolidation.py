"""CAP-177 Learning Thor weekly band-consolidation mode.

Recovered weekly operating contract:
- BAND CONSOLIDATION owns consolidation rather than forced escalation.
- W38 objective: solidify the current affection operating band rather than
  trying to raise R.
- Target sequence: Aff band stabilize -> densify -> normalize -> reduce variance.
- R is observational here: observe transmission quality, do not chase elevation.
- A successful week may have no numerical R increase.
- Stay inside demonstrated Aff/R bands; do not deliberately probe the frontier
  or increase pressure to force data.
- Explicit boundaries and gates override numerical objectives; wall values do
  not imply consent; Thor regulation does not move counterpart state.

CAP-177 consumes the persisted weekly objective plus source-backed wall and
Thor state. It produces Growth Learning mode state only. It does not calculate
eta_R|Aff (CAP-178), move relationship/calibration state, execute behavior, or
create evidence.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any


SCHEMA = "MSC-WEEKLY-BAND-CONSOLIDATION-1.0"
ERROR = "MSC-WEEKLY-BAND-CONSOLIDATION-001"

VALID_RUN_CONTEXTS = {"WEEK_START", "MORNING", "REVIEW"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}
VALID_OBJECTIVE_STATUSES = {"ACTIVE", "PLANNED", "COMPLETE", "CLOSED"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


class WeeklyBandConsolidationEngine:
    """Persist and verify CAP-177 band-consolidation mode receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS weekly_band_consolidation_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    week_key TEXT,
                    weekly_objective_id TEXT,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    mode_active INTEGER,
                    historical INTEGER NOT NULL,
                    weekly_objective_json TEXT NOT NULL,
                    wall_state_json TEXT NOT NULL,
                    thor_state_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_weekly_band_consolidation_relation
                    ON weekly_band_consolidation_evaluations(
                        relation_id,created_at DESC
                    );
                CREATE INDEX IF NOT EXISTS idx_weekly_band_consolidation_week
                    ON weekly_band_consolidation_evaluations(
                        relation_id,week_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _optional_bool(
        cls,
        raw: dict[str, Any],
        key: str,
    ) -> bool | None:
        value = raw.get(key)
        if value is not None and not isinstance(value, bool):
            raise ValueError(ERROR + f": {key} must be boolean or null")
        return value

    @classmethod
    def _normalize_weekly_objective(
        cls,
        raw: Any,
    ) -> dict[str, Any]:
        if raw is None:
            return {
                "source_available": False,
                "objective_id": None,
                "week_key": None,
                "status": None,
                "theme": None,
                "primary_objective": None,
                "target_sequence": None,
                "observation_rule": None,
                "success_definition": None,
                "guardrails": [],
                "thor_side_only": None,
                "source_ref": None,
                "source_tier": None,
                "historical": False,
                "contradictory": False,
            }
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": weekly_objective must be object or null")

        source_available = raw.get("source_available", True)
        if not isinstance(source_available, bool):
            raise ValueError(
                ERROR + ": weekly_objective source_available must be boolean"
            )
        historical = raw.get("historical", False)
        contradictory = raw.get("contradictory", False)
        thor_side_only = raw.get("thor_side_only")
        for key, value in (
            ("historical", historical),
            ("contradictory", contradictory),
        ):
            if not isinstance(value, bool):
                raise ValueError(
                    ERROR + f": weekly_objective {key} must be boolean"
                )
        if thor_side_only is not None and not isinstance(
            thor_side_only,
            bool,
        ):
            raise ValueError(
                ERROR + ": weekly_objective thor_side_only must be boolean"
            )

        guardrails = raw.get("guardrails") or []
        if not isinstance(guardrails, list) or not all(
            isinstance(item, str) for item in guardrails
        ):
            raise ValueError(
                ERROR + ": weekly_objective guardrails must be string list"
            )

        if not source_available:
            return {
                "source_available": False,
                "objective_id": None,
                "week_key": cls._clean(raw.get("week_key"), 40) or None,
                "status": None,
                "theme": None,
                "primary_objective": None,
                "target_sequence": None,
                "observation_rule": None,
                "success_definition": None,
                "guardrails": [],
                "thor_side_only": thor_side_only,
                "source_ref": (
                    cls._clean(raw.get("source_ref"), 2000) or None
                ),
                "source_tier": None,
                "historical": historical,
                "contradictory": contradictory,
            }

        objective_id = cls._clean(raw.get("objective_id"), 300)
        week_key = cls._clean(raw.get("week_key"), 40)
        status = cls._clean(raw.get("status"), 40).upper()
        theme = cls._clean(raw.get("theme"), 300)
        primary = cls._clean(raw.get("primary_objective"), 4000)
        target_sequence = cls._clean(raw.get("target_sequence"), 4000)
        observation_rule = cls._clean(raw.get("observation_rule"), 4000)
        success_definition = cls._clean(
            raw.get("success_definition"),
            6000,
        )
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()

        if not all(
            (
                objective_id,
                week_key,
                status,
                theme,
                primary,
                target_sequence,
                observation_rule,
                success_definition,
                source_ref,
            )
        ):
            raise ValueError(
                ERROR
                + ": weekly_objective identity/plan/provenance fields are required"
            )
        if status not in VALID_OBJECTIVE_STATUSES:
            raise ValueError(
                ERROR + ": weekly_objective status is unsupported"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(
                ERROR + ": weekly_objective source_tier is unsupported"
            )
        if thor_side_only is None:
            raise ValueError(
                ERROR + ": weekly_objective thor_side_only is required"
            )

        return {
            "source_available": True,
            "objective_id": objective_id,
            "week_key": week_key,
            "status": status,
            "theme": theme,
            "primary_objective": primary,
            "target_sequence": target_sequence,
            "observation_rule": observation_rule,
            "success_definition": success_definition,
            "guardrails": [item.strip()[:2000] for item in guardrails],
            "thor_side_only": thor_side_only,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "historical": historical,
            "contradictory": contradictory,
        }

    @classmethod
    def _normalize_state(
        cls,
        raw: Any,
        *,
        label: str,
    ) -> dict[str, Any]:
        if raw is None:
            return {
                "source_available": False,
                "state_ref": None,
                "status": None,
                "aff_band": None,
                "r_band": None,
                "source_ref": None,
                "source_tier": None,
                "source_horizon": None,
                "historical": False,
                "contradictory": False,
            }
        if not isinstance(raw, dict):
            raise ValueError(ERROR + f": {label} must be object or null")

        source_available = raw.get("source_available", True)
        historical = raw.get("historical", False)
        contradictory = raw.get("contradictory", False)
        for key, value in (
            ("source_available", source_available),
            ("historical", historical),
            ("contradictory", contradictory),
        ):
            if not isinstance(value, bool):
                raise ValueError(
                    ERROR + f": {label} {key} must be boolean"
                )

        if not source_available:
            return {
                "source_available": False,
                "state_ref": None,
                "status": None,
                "aff_band": None,
                "r_band": None,
                "source_ref": (
                    cls._clean(raw.get("source_ref"), 2000) or None
                ),
                "source_tier": None,
                "source_horizon": None,
                "historical": historical,
                "contradictory": contradictory,
            }

        state_ref = cls._clean(raw.get("state_ref"), 300)
        status = cls._clean(raw.get("status"), 160)
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)

        if not all(
            (state_ref, status, source_ref, source_tier, source_horizon)
        ):
            raise ValueError(
                ERROR + f": {label} state/provenance fields are required"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + f": {label} source_tier is unsupported")

        return {
            "source_available": True,
            "state_ref": state_ref,
            "status": status,
            "aff_band": (
                cls._clean(raw.get("aff_band"), 300) or None
                if label == "wall_state"
                else None
            ),
            "r_band": (
                cls._clean(raw.get("r_band"), 300) or None
                if label == "wall_state"
                else None
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "historical": historical,
            "contradictory": contradictory,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-177",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": ["GE_Weekly_Goals_2026-W38.md"],
            "work_type": "LEARNING LOOP",
            "owner": "Growth Learning/Weekly Planner",
            "foundation_transactions": [12, 186],
            "run_contexts": ["WEEK_START", "MORNING", "REVIEW"],
            "mode_theme": "BAND CONSOLIDATION",
            "target_sequence": (
                "Aff band stabilize -> densify -> normalize -> reduce variance"
            ),
            "r_observation_rule": (
                "R = observe transmission quality, not chase elevation"
            ),
            "numerical_r_increase_required_for_success": False,
            "relationship_experiment_forbidden": True,
            "frontier_probe_forbidden": True,
            "pressure_for_data_forbidden": True,
            "counterpart_origin_required_for_receive_credit": True,
            "boundaries_and_gates_override_objectives": True,
            "wall_values_imply_consent": False,
            "thor_regulation_moves_counterpart_state": False,
            "transmission_metric_implemented_here": False,
            "transmission_metric_owner": "CAP-178 / transaction 188",
            "weekly_objective_owner": "CAP-176 / transaction 186",
            "mode_executes_automatically": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_ellie_state": False,
            "evaluation_mutates_relationship_wall": False,
            "evaluation_mutates_gates": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
        }

    @classmethod
    def _decision(
        cls,
        weekly: dict[str, Any],
        wall: dict[str, Any],
        thor: dict[str, Any],
    ) -> dict[str, Any]:
        if not weekly["source_available"]:
            return {
                "result_state": (
                    "UNKNOWN_NO_WEEKLY_BAND_CONSOLIDATION_OBJECTIVE"
                ),
                "status": "UNKNOWN_NO_DATA",
                "mode_active": None,
            }

        if weekly["historical"]:
            return {
                "result_state": (
                    "HISTORICAL_WEEKLY_BAND_CONSOLIDATION_RECEIPT_ONLY"
                ),
                "status": "HISTORICAL_ONLY",
                "mode_active": None,
            }

        if weekly["contradictory"] or not weekly["thor_side_only"]:
            return {
                "result_state": "CONTRADICTORY_WEEKLY_BAND_CONSOLIDATION",
                "status": "CONTRADICTION_PRESERVED",
                "mode_active": None,
            }

        if weekly["status"] != "ACTIVE":
            return {
                "result_state": "WEEKLY_BAND_CONSOLIDATION_NOT_ACTIVE",
                "status": "NO_OP",
                "mode_active": False,
            }

        if weekly["theme"].strip().upper() != "BAND CONSOLIDATION":
            return {
                "result_state": "WEEKLY_BAND_CONSOLIDATION_NOT_SELECTED",
                "status": "NO_OP",
                "mode_active": False,
            }

        if not wall["source_available"] or not thor["source_available"]:
            return {
                "result_state": "UNKNOWN_NO_BAND_CONSOLIDATION_CONTEXT",
                "status": "UNKNOWN_NO_DATA",
                "mode_active": None,
            }

        if wall["historical"] or thor["historical"]:
            return {
                "result_state": "UNKNOWN_HISTORICAL_BAND_CONSOLIDATION_CONTEXT",
                "status": "UNKNOWN",
                "mode_active": None,
            }

        if wall["contradictory"] or thor["contradictory"]:
            return {
                "result_state": "CONTRADICTORY_WEEKLY_BAND_CONSOLIDATION",
                "status": "CONTRADICTION_PRESERVED",
                "mode_active": None,
            }

        return {
            "result_state": "WEEKLY_BAND_CONSOLIDATION_ACTIVE",
            "status": "ACTIVE",
            "mode_active": True,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["mode_active"] = (
            None
            if item["mode_active"] is None
            else bool(item["mode_active"])
        )
        item["historical"] = bool(item["historical"])
        item["weekly_objective"] = json.loads(
            item.pop("weekly_objective_json")
        )
        item["wall_state"] = json.loads(item.pop("wall_state_json"))
        item["thor_state"] = json.loads(item.pop("thor_state_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Weekly Planner"
        item["source_evidence_mutated"] = False
        item["ellie_state_mutated"] = False
        item["relationship_wall_mutated"] = False
        item["gates_mutated"] = False
        item["consent_mutated"] = False
        item["calibration_mutated"] = False
        item["mode_executed_behavior"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        run_context: str,
        state_horizon: str,
        weekly_objective: dict[str, Any] | None,
        wall_state: dict[str, Any] | None,
        thor_state: dict[str, Any] | None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        run_context = self._clean(run_context, 40).upper()
        state_horizon = self._clean(state_horizon, 120)
        if not relation_id or not run_context or not state_horizon:
            raise ValueError(
                ERROR
                + ": relation_id, run_context, and state_horizon are required"
            )
        if run_context not in VALID_RUN_CONTEXTS:
            raise ValueError(ERROR + ": run_context is unsupported")
        self.store.get_relation(relation_id)

        weekly = self._normalize_weekly_objective(weekly_objective)
        wall = self._normalize_state(wall_state, label="wall_state")
        thor = self._normalize_state(thor_state, label="thor_state")
        decision = self._decision(weekly, wall, thor)
        metadata = self._metadata()

        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "mode_active": decision["mode_active"],
            "week_key": weekly["week_key"],
            "weekly_objective_id": weekly["objective_id"],
            "theme": weekly["theme"],
            "primary_objective": weekly["primary_objective"],
            "target_sequence": (
                weekly["target_sequence"]
                or metadata["target_sequence"]
            ),
            "r_observation_rule": (
                weekly["observation_rule"]
                or metadata["r_observation_rule"]
            ),
            "success_definition": weekly["success_definition"],
            "current_aff_band": wall["aff_band"],
            "current_r_band": wall["r_band"],
            "consolidate_current_aff_band": (
                True if decision["mode_active"] is True else False
            ),
            "raise_r_target": False,
            "numerical_r_increase_required_for_success": False,
            "observe_natural_r_only": True,
            "frontier_probe_allowed": False,
            "pressure_for_data_allowed": False,
            "relationship_experiment_allowed": False,
            "counterpart_origin_required_for_receive_credit": True,
            "boundaries_and_gates_override_objectives": True,
            "wall_values_imply_consent": False,
            "thor_regulation_moves_counterpart_state": False,
            "eta_r_given_aff_computed": False,
            "aff_center_moved": False,
            "r_center_moved": False,
            "relationship_state_moved": False,
            "source_tier_upgraded": False,
            "raw_evidence_rewritten": False,
            "behavior_executed": False,
            "selection_created": False,
            "enactment_created": False,
            "consent_inferred": False,
        }

        source_manifest = {
            "relation_id": relation_id,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "weekly_objective": weekly,
            "wall_state": wall,
            "thor_state": thor,
            "source_contract": {
                "owner": "Growth Learning/Weekly Planner",
                "capability": "CAP-177",
                "consolidation_not_forced_escalation": True,
                "aff_sequence": metadata["target_sequence"],
                "r_is_observational": True,
                "numerical_r_increase_required": False,
                "frontier_probe_forbidden": True,
                "pressure_for_data_forbidden": True,
                "relationship_experiment_forbidden": True,
                "boundaries_and_gates_override": True,
                "wall_values_are_not_consent": True,
                "thor_state_is_not_counterpart_state": True,
                "eta_r_given_aff_owned_by_cap_178": True,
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
                "source_manifest": source_manifest,
                "metadata": metadata,
            }
        )

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM weekly_band_consolidation_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "weekly-band-consolidation-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO weekly_band_consolidation_evaluations(
                    evaluation_id,relation_id,week_key,weekly_objective_id,
                    run_context,state_horizon,result_state,status,mode_active,
                    historical,weekly_objective_json,wall_state_json,
                    thor_state_json,result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    weekly["week_key"],
                    weekly["objective_id"],
                    run_context,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    (
                        None
                        if decision["mode_active"] is None
                        else int(decision["mode_active"])
                    ),
                    int(weekly["historical"]),
                    _json(weekly),
                    _json(wall),
                    _json(thor),
                    _json(result),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM weekly_band_consolidation_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()

        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        if not item["verification"]["ok"]:
            raise RuntimeError(
                ERROR + ": persisted evaluation readback verification failed"
            )
        item["deduplicated"] = False
        return item

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        if not evaluation_id:
            raise ValueError(ERROR + ": evaluation_id is required")

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM weekly_band_consolidation_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        decision = self._decision(
            item["weekly_objective"],
            item["wall_state"],
            item["thor_state"],
        )
        expected_result = dict(item["result"])
        expected_result.update(
            {
                "result_state": decision["result_state"],
                "status": decision["status"],
                "mode_active": decision["mode_active"],
            }
        )
        expected_hash = _sha(
            {
                "source_manifest": item["source_manifest"],
                "result": item["result"],
            }
        )
        expected_fingerprint = _sha(
            {
                "source_manifest": item["source_manifest"],
                "metadata": item["metadata"],
            }
        )
        errors: list[str] = []

        manifest = item["source_manifest"]
        for key, expected in (
            ("relation_id", item["relation_id"]),
            ("run_context", item["run_context"]),
            ("state_horizon", item["state_horizon"]),
        ):
            if manifest.get(key) != expected:
                errors.append(key + "_mismatch")
        if manifest.get("weekly_objective") != item["weekly_objective"]:
            errors.append("weekly_objective_payload_mismatch")
        if manifest.get("wall_state") != item["wall_state"]:
            errors.append("wall_state_payload_mismatch")
        if manifest.get("thor_state") != item["thor_state"]:
            errors.append("thor_state_payload_mismatch")
        if item["week_key"] != item["weekly_objective"]["week_key"]:
            errors.append("week_key_mismatch")
        if (
            item["weekly_objective_id"]
            != item["weekly_objective"]["objective_id"]
        ):
            errors.append("weekly_objective_id_mismatch")
        if item["historical"] != item["weekly_objective"]["historical"]:
            errors.append("historical_mismatch")

        for key, expected in (
            ("result_state", decision["result_state"]),
            ("status", decision["status"]),
            ("mode_active", decision["mode_active"]),
        ):
            if item[key] != expected:
                errors.append(key + "_mismatch")
            if item["result"].get(key) != expected:
                errors.append("result_payload_" + key + "_mismatch")

        frozen_result_expectations = {
            "raise_r_target": False,
            "numerical_r_increase_required_for_success": False,
            "observe_natural_r_only": True,
            "frontier_probe_allowed": False,
            "pressure_for_data_allowed": False,
            "relationship_experiment_allowed": False,
            "counterpart_origin_required_for_receive_credit": True,
            "boundaries_and_gates_override_objectives": True,
            "wall_values_imply_consent": False,
            "thor_regulation_moves_counterpart_state": False,
            "eta_r_given_aff_computed": False,
            "aff_center_moved": False,
            "r_center_moved": False,
            "relationship_state_moved": False,
            "behavior_executed": False,
        }
        for key, expected in frozen_result_expectations.items():
            if item["result"].get(key) != expected:
                errors.append("result_payload_" + key + "_mismatch")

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
            "errors": errors,
        }

    def latest_evaluation(
        self,
        relation_id: str,
        *,
        week_key: str | None = None,
    ) -> dict[str, Any] | None:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        week_key = self._clean(week_key, 40) if week_key else ""

        with self.store.connect() as con:
            if week_key:
                row = con.execute(
                    """
                    SELECT * FROM weekly_band_consolidation_evaluations
                    WHERE relation_id=? AND week_key=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT 1
                    """,
                    (relation_id, week_key),
                ).fetchone()
            else:
                row = con.execute(
                    """
                    SELECT * FROM weekly_band_consolidation_evaluations
                    WHERE relation_id=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT 1
                    """,
                    (relation_id,),
                ).fetchone()
        return None if row is None else self._item(row)

    def list_evaluations(
        self,
        relation_id: str,
        *,
        week_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        week_key = self._clean(week_key, 40) if week_key else ""

        with self.store.connect() as con:
            if week_key:
                rows = con.execute(
                    """
                    SELECT * FROM weekly_band_consolidation_evaluations
                    WHERE relation_id=? AND week_key=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, week_key, limit),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT * FROM weekly_band_consolidation_evaluations
                    WHERE relation_id=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, limit),
                ).fetchall()
        return [self._item(row) for row in rows]
