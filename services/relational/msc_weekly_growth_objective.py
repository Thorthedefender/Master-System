"""CAP-176 Learning Thor weekly growth objective state.

Recovered W38 source contract:
- window: 2026-09-15 through 2026-09-21
- status: ACTIVE
- theme: BAND CONSOLIDATION
- scope: Thor-side growth/operating objective only
- primary objective: solidify the current affection operating band rather than
  trying to raise R
- target sequence: Aff band stabilize -> densify -> normalize -> reduce variance
- R rule: observe transmission quality, not chase elevation

The weekly objective persists across mornings/reviews inside the same source
week (PAT-066). This module owns weekly-objective installation/carry/review
state only. CAP-177 owns band-consolidation mode mechanics and CAP-178 owns the
eta_R|Aff metric.

Weekly objective state is Thor-side derived state. It cannot create or mutate
counterpart state, relationship walls, gates, consent, calibration, or execute
behavior.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import date
from typing import Any


SCHEMA = "MSC-WEEKLY-GROWTH-OBJECTIVE-1.0"
ERROR = "MSC-WEEKLY-GROWTH-OBJECTIVE-001"

VALID_RUN_CONTEXTS = {"WEEK_START", "MORNING", "REVIEW"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}
VALID_PLAN_STATUSES = {"ACTIVE", "PLANNED", "COMPLETE", "CLOSED"}
_WEEK_RE = re.compile(r"^\d{4}-W\d{2}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


class WeeklyGrowthObjectiveEngine:
    """Persist source-defined weekly objective state and same-week carry."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS weekly_growth_objectives (
                    objective_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    week_key TEXT NOT NULL,
                    window_start TEXT NOT NULL,
                    window_end TEXT NOT NULL,
                    plan_status TEXT NOT NULL,
                    theme TEXT NOT NULL,
                    primary_objective TEXT NOT NULL,
                    target_sequence TEXT NOT NULL,
                    observation_rule TEXT NOT NULL,
                    success_definition TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    installed_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    UNIQUE(relation_id,week_key)
                );
                CREATE INDEX IF NOT EXISTS idx_weekly_growth_objective_relation
                    ON weekly_growth_objectives(
                        relation_id,window_start DESC,week_key DESC
                    );

                CREATE TABLE IF NOT EXISTS weekly_growth_objective_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    week_key TEXT NOT NULL,
                    objective_id TEXT,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    live_active INTEGER,
                    carried_forward INTEGER NOT NULL,
                    historical INTEGER NOT NULL,
                    plan_json TEXT NOT NULL,
                    growth_state_json TEXT NOT NULL,
                    prior_weekly_result_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_weekly_growth_eval_relation
                    ON weekly_growth_objective_evaluations(
                        relation_id,week_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _normalize_plan(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": weekly_plan must be an object")

        week_key = cls._clean(raw.get("week_key"), 40)
        window_start = cls._clean(raw.get("window_start"), 20)
        window_end = cls._clean(raw.get("window_end"), 20)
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
        observed_at = cls._clean(raw.get("observed_at"), 120)
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)
        source_available = raw.get("source_available", True)
        thor_side_only = raw.get("thor_side_only")

        if not isinstance(source_available, bool):
            raise ValueError(
                ERROR + ": weekly_plan source_available must be boolean"
            )
        if not _WEEK_RE.match(week_key):
            raise ValueError(ERROR + ": weekly_plan week_key is invalid")
        if not source_ref or not observed_at:
            raise ValueError(
                ERROR + ": weekly_plan source provenance is required"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": weekly_plan source_tier is unsupported")
        if not isinstance(historical, bool):
            raise ValueError(
                ERROR + ": weekly_plan historical must be boolean"
            )
        if not isinstance(contradictory, bool):
            raise ValueError(
                ERROR + ": weekly_plan contradictory must be boolean"
            )

        if source_available:
            try:
                start = date.fromisoformat(window_start)
                end = date.fromisoformat(window_end)
            except ValueError as exc:
                raise ValueError(
                    ERROR + ": weekly_plan window dates are invalid"
                ) from exc
            if end < start:
                raise ValueError(
                    ERROR + ": weekly_plan window_end precedes window_start"
                )
            if status not in VALID_PLAN_STATUSES:
                raise ValueError(
                    ERROR + ": weekly_plan status is unsupported"
                )
            if not all(
                (
                    theme,
                    primary,
                    target_sequence,
                    observation_rule,
                    success_definition,
                )
            ):
                raise ValueError(
                    ERROR
                    + ": weekly_plan source/objective fields are required"
                )
            if not isinstance(thor_side_only, bool):
                raise ValueError(
                    ERROR + ": weekly_plan thor_side_only must be boolean"
                )
        else:
            window_start = ""
            window_end = ""
            status = "UNKNOWN_NO_DATA"
            theme = ""
            thor_side_only = None
            primary = ""
            target_sequence = ""
            observation_rule = ""
            success_definition = ""

        guardrails_raw = raw.get("guardrails") or []
        measures_raw = raw.get("measures") or []
        if not isinstance(guardrails_raw, list):
            raise ValueError(ERROR + ": weekly_plan guardrails must be a list")
        if not isinstance(measures_raw, list):
            raise ValueError(ERROR + ": weekly_plan measures must be a list")
        guardrails = [
            cls._clean(value, 1200)
            for value in guardrails_raw
            if cls._clean(value, 1200)
        ]
        measures = [
            cls._clean(value, 1200)
            for value in measures_raw
            if cls._clean(value, 1200)
        ]

        return {
            "week_key": week_key,
            "source_available": source_available,
            "window_start": window_start,
            "window_end": window_end,
            "status": status,
            "theme": theme,
            "thor_side_only": thor_side_only,
            "primary_objective": primary,
            "target_sequence": target_sequence,
            "observation_rule": observation_rule,
            "success_definition": success_definition,
            "measures": measures,
            "guardrails": guardrails,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    @classmethod
    def _normalize_growth_state(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": growth_state must be an object")
        state_ref = cls._clean(raw.get("state_ref"), 2000)
        status = cls._clean(raw.get("status"), 160).upper()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        historical = raw.get("historical", False)
        contradictory = raw.get("contradictory", False)
        if not state_ref or not status or not source_horizon:
            raise ValueError(
                ERROR + ": growth_state provenance fields are required"
            )
        if not isinstance(historical, bool) or not isinstance(
            contradictory,
            bool,
        ):
            raise ValueError(
                ERROR
                + ": growth_state historical/contradictory must be boolean"
            )
        return {
            "state_ref": state_ref,
            "status": status,
            "source_horizon": source_horizon,
            "historical": historical,
            "contradictory": contradictory,
            "summary": cls._clean(raw.get("summary"), 5000) or None,
        }

    @classmethod
    def _normalize_prior(cls, raw: Any) -> dict[str, Any] | None:
        if raw is None:
            return None
        if not isinstance(raw, dict):
            raise ValueError(
                ERROR + ": prior_weekly_result must be an object or null"
            )
        week_key = cls._clean(raw.get("week_key"), 40)
        objective_id = cls._clean(raw.get("objective_id"), 300) or None
        primary = cls._clean(raw.get("primary_objective"), 4000) or None
        status = cls._clean(raw.get("status"), 160).upper()
        source_ref = cls._clean(raw.get("source_ref"), 2000) or None
        if not week_key or not _WEEK_RE.match(week_key) or not status:
            raise ValueError(
                ERROR + ": prior_weekly_result week_key/status are required"
            )
        return {
            "week_key": week_key,
            "objective_id": objective_id,
            "primary_objective": primary,
            "status": status,
            "source_ref": source_ref,
            "result_summary": (
                cls._clean(raw.get("result_summary"), 5000) or None
            ),
        }

    @staticmethod
    def _horizon_date(state_horizon: str) -> date:
        match = _DATE_RE.match(state_horizon)
        if match is None:
            raise ValueError(ERROR + ": state_horizon must begin YYYY-MM-DD")
        try:
            return date.fromisoformat(match.group(0))
        except ValueError as exc:
            raise ValueError(ERROR + ": state_horizon date is invalid") from exc

    @staticmethod
    def _objective_core(plan: dict[str, Any]) -> dict[str, Any]:
        return {
            "week_key": plan["week_key"],
            "source_available": plan["source_available"],
            "window_start": plan["window_start"],
            "window_end": plan["window_end"],
            "theme": plan["theme"],
            "thor_side_only": plan["thor_side_only"],
            "primary_objective": plan["primary_objective"],
            "target_sequence": plan["target_sequence"],
            "observation_rule": plan["observation_rule"],
            "success_definition": plan["success_definition"],
            "measures": plan["measures"],
            "guardrails": plan["guardrails"],
            "source_ref": plan["source_ref"],
            "source_tier": plan["source_tier"],
        }

    @classmethod
    def _objective_id(
        cls,
        relation_id: str,
        plan: dict[str, Any],
    ) -> str:
        digest = _sha(
            {
                "relation_id": relation_id,
                "objective": cls._objective_core(plan),
            }
        )[:32]
        return "weekly-growth-objective-" + digest

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-176",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": [
                "GE_Weekly_Goals_2026-W38.md",
                "PAT-066",
            ],
            "work_type": "LEARNING LOOP",
            "owner": "Growth Learning/Weekly Planner",
            "foundation_transactions": [12, 185],
            "run_contexts": ["WEEK_START", "MORNING", "REVIEW"],
            "same_week_next_morning_objective_persists": True,
            "weekly_objective_is_thor_side_only": True,
            "weekly_objective_is_ellie_side_evidence": False,
            "same_week_carry_can_reselect_objective": False,
            "missing_source_is_assumed_active": False,
            "missing_source_result": "UNKNOWN_NO_DATA",
            "historical_growth_context_activates_live_objective": False,
            "contradictions_are_preserved": True,
            "historical_plan_creates_live_objective": False,
            "band_consolidation_mode_implemented_here": False,
            "transmission_metric_implemented_here": False,
            "band_consolidation_owner": "CAP-177 / transaction 187",
            "transmission_metric_owner": "CAP-178 / transaction 188",
            "source_tier_upgraded": False,
            "raw_evidence_rewritten": False,
            "objective_executes_automatically": False,
            "objective_implies_counterpart_desire": False,
            "objective_moves_relationship_state": False,
            "objective_implies_selection": False,
            "objective_implies_enactment": False,
            "objective_implies_consent": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_ellie_state": False,
            "evaluation_mutates_relationship_wall": False,
            "evaluation_mutates_gates": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
        }

    def _stored_objective(
        self,
        relation_id: str,
        week_key: str,
    ) -> dict[str, Any] | None:
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM weekly_growth_objectives
                WHERE relation_id=? AND week_key=?
                """,
                (relation_id, week_key),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["plan"] = json.loads(item.pop("plan_json"))
        item["schema"] = SCHEMA
        return item

    @classmethod
    def _plan_matches_stored(
        cls,
        plan: dict[str, Any],
        stored: dict[str, Any],
    ) -> bool:
        return cls._objective_core(plan) == cls._objective_core(
            stored["plan"]
        )

    def _decision(
        self,
        *,
        relation_id: str,
        run_context: str,
        state_horizon: str,
        plan: dict[str, Any],
        growth_state: dict[str, Any],
        prior: dict[str, Any] | None,
        stored: dict[str, Any] | None,
    ) -> dict[str, Any]:
        horizon_date = self._horizon_date(state_horizon)

        if not plan["source_available"]:
            return {
                "result_state": "UNKNOWN_NO_WEEKLY_GROWTH_OBJECTIVE_SOURCE",
                "status": "UNKNOWN_NO_DATA",
                "live_active": None,
                "carried_forward": False,
                "objective_id": None,
                "install_live": False,
            }

        start = date.fromisoformat(plan["window_start"])
        end = date.fromisoformat(plan["window_end"])

        if plan["historical"]:
            return {
                "result_state": (
                    "HISTORICAL_WEEKLY_GROWTH_OBJECTIVE_RECEIPT_ONLY"
                ),
                "status": "HISTORICAL_ONLY",
                "live_active": None,
                "carried_forward": False,
                "objective_id": None,
                "install_live": False,
            }

        if growth_state["historical"]:
            return {
                "result_state": "UNKNOWN_HISTORICAL_GROWTH_CONTEXT",
                "status": "UNKNOWN",
                "live_active": None,
                "carried_forward": False,
                "objective_id": (
                    stored["objective_id"] if stored is not None else None
                ),
                "install_live": False,
            }

        contradictory = (
            plan["contradictory"]
            or growth_state["contradictory"]
            or not plan["thor_side_only"]
        )
        if stored is not None and not self._plan_matches_stored(plan, stored):
            contradictory = True
        if (
            prior is not None
            and prior["week_key"] == plan["week_key"]
            and prior["primary_objective"] is not None
            and prior["primary_objective"] != plan["primary_objective"]
        ):
            contradictory = True
        if contradictory:
            return {
                "result_state": "CONTRADICTORY_WEEKLY_GROWTH_OBJECTIVE",
                "status": "CONTRADICTION_PRESERVED",
                "live_active": None,
                "carried_forward": False,
                "objective_id": (
                    stored["objective_id"] if stored is not None else None
                ),
                "install_live": False,
            }

        if horizon_date < start:
            return {
                "result_state": "WEEKLY_GROWTH_OBJECTIVE_NOT_STARTED",
                "status": "PLANNED",
                "live_active": False,
                "carried_forward": False,
                "objective_id": (
                    stored["objective_id"] if stored is not None else None
                ),
                "install_live": False,
            }

        if horizon_date > end or plan["status"] in {"COMPLETE", "CLOSED"}:
            return {
                "result_state": "WEEKLY_GROWTH_OBJECTIVE_WINDOW_CLOSED",
                "status": "CLOSED",
                "live_active": False,
                "carried_forward": False,
                "objective_id": (
                    stored["objective_id"] if stored is not None else None
                ),
                "install_live": False,
            }

        if plan["status"] != "ACTIVE":
            return {
                "result_state": "UNKNOWN_WEEKLY_GROWTH_OBJECTIVE",
                "status": "UNKNOWN",
                "live_active": None,
                "carried_forward": False,
                "objective_id": None,
                "install_live": False,
            }

        if stored is None:
            return {
                "result_state": "WEEKLY_GROWTH_OBJECTIVE_INSTALLED",
                "status": "ACTIVE",
                "live_active": True,
                "carried_forward": False,
                "objective_id": self._objective_id(relation_id, plan),
                "install_live": True,
            }

        if run_context == "REVIEW":
            result_state = "WEEKLY_GROWTH_OBJECTIVE_REVIEWED_ACTIVE"
        else:
            result_state = "WEEKLY_GROWTH_OBJECTIVE_CARRIED_FORWARD"
        return {
            "result_state": result_state,
            "status": "ACTIVE",
            "live_active": True,
            "carried_forward": True,
            "objective_id": stored["objective_id"],
            "install_live": False,
        }

    @staticmethod
    def _source_hash(
        source_manifest: dict[str, Any],
        result: dict[str, Any],
    ) -> str:
        return _sha(
            {
                "source_manifest": source_manifest,
                "result": result,
            }
        )

    @staticmethod
    def _fingerprint(
        source_manifest: dict[str, Any],
        metadata: dict[str, Any],
    ) -> str:
        # Idempotency is keyed to the normalized request, not mutable stored
        # state or the derived result. Replaying the same source request after
        # first installation therefore returns the original verified receipt.
        return _sha(
            {
                "source_manifest": source_manifest,
                "metadata": metadata,
            }
        )

    @staticmethod
    def _evaluation_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["live_active"] = (
            None
            if item["live_active"] is None
            else bool(item["live_active"])
        )
        item["carried_forward"] = bool(item["carried_forward"])
        item["historical"] = bool(item["historical"])
        item["weekly_plan"] = json.loads(item.pop("plan_json"))
        item["growth_state"] = json.loads(item.pop("growth_state_json"))
        item["prior_weekly_result"] = json.loads(
            item.pop("prior_weekly_result_json")
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Weekly Planner"
        item["ellie_state_mutated"] = False
        item["relationship_wall_mutated"] = False
        item["gates_mutated"] = False
        item["consent_mutated"] = False
        item["calibration_mutated"] = False
        item["source_evidence_mutated"] = False
        item["objective_executed"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        run_context: str,
        state_horizon: str,
        weekly_plan: dict[str, Any],
        growth_state: dict[str, Any],
        prior_weekly_result: dict[str, Any] | None = None,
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

        plan = self._normalize_plan(weekly_plan)
        growth = self._normalize_growth_state(growth_state)
        prior = self._normalize_prior(prior_weekly_result)
        stored = self._stored_objective(relation_id, plan["week_key"])

        decision = self._decision(
            relation_id=relation_id,
            run_context=run_context,
            state_horizon=state_horizon,
            plan=plan,
            growth_state=growth,
            prior=prior,
            stored=stored,
        )
        metadata = self._metadata()

        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "week_key": plan["week_key"],
            "window_start": plan["window_start"],
            "window_end": plan["window_end"],
            "objective_id": decision["objective_id"],
            "live_objective_active": decision["live_active"],
            "same_week_objective_carried_forward": decision[
                "carried_forward"
            ],
            "theme": plan["theme"],
            "primary_objective": plan["primary_objective"],
            "target_sequence": plan["target_sequence"],
            "observation_rule": plan["observation_rule"],
            "success_definition": plan["success_definition"],
            "measures": plan["measures"],
            "guardrails": plan["guardrails"],
            "thor_side_only": plan["thor_side_only"],
            "source_tier": plan["source_tier"],
            "historical": plan["historical"],
            "prior_weekly_result": prior,
            "band_consolidation_mode_applied": False,
            "transmission_metric_computed": False,
            "source_tier_upgraded": False,
            "raw_evidence_rewritten": False,
            "objective_executed": False,
            "ellie_state_inferred": False,
            "relationship_wall_motion_performed": False,
            "relationship_selection_performed": False,
            "enactment_performed": False,
            "gate_motion_performed": False,
            "consent_change_performed": False,
            "calibration_change_performed": False,
        }
        source_manifest = {
            "relation_id": relation_id,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "weekly_plan": plan,
            "growth_state": growth,
            "prior_weekly_result": prior,
            "source_contract": {
                "owner": "Growth Learning/Weekly Planner",
                "capability": "CAP-176",
                "same_week_next_morning_objective_persists": True,
                "weekly_objective_is_thor_side_only": True,
                "weekly_objective_is_not_ellie_side_evidence": True,
                "same_week_carry_does_not_reselect_objective": True,
                "week_window_is_source_bounded": True,
                "missing_or_nonactive_plan_is_not_assumed_active": True,
                "missing_source_yields_unknown_no_data": True,
                "historical_growth_context_cannot_activate_live_objective": True,
                "contradictions_are_preserved": True,
                "historical_plan_cannot_create_live_objective": True,
                "band_consolidation_mode_is_separate_capability": True,
                "transmission_metric_is_separate_capability": True,
                "raw_evidence_is_immutable": True,
                "objective_does_not_execute_automatically": True,
                "weekly_objective_does_not_move_relationship_state": True,
                "weekly_objective_does_not_create_selection": True,
                "weekly_objective_does_not_redefine_gates_or_consent": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_manifest, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM weekly_growth_objective_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._evaluation_item(row)
            item["weekly_objective"] = (
                self._stored_objective(relation_id, plan["week_key"])
                if item["objective_id"] is not None
                else None
            )
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        if decision["install_live"]:
            objective_id = decision["objective_id"]
            with self.store.connect() as con:
                con.execute(
                    """
                    INSERT INTO weekly_growth_objectives(
                        objective_id,relation_id,week_key,window_start,
                        window_end,plan_status,theme,primary_objective,
                        target_sequence,observation_rule,
                        success_definition,plan_json,
                        source_manifest_sha256,source_ref,source_tier,
                        installed_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        objective_id,
                        relation_id,
                        plan["week_key"],
                        plan["window_start"],
                        plan["window_end"],
                        plan["status"],
                        plan["theme"],
                        plan["primary_objective"],
                        plan["target_sequence"],
                        plan["observation_rule"],
                        plan["success_definition"],
                        _json(plan),
                        _sha(self._objective_core(plan)),
                        plan["source_ref"],
                        plan["source_tier"],
                        state_horizon,
                    ),
                )

        evaluation_id = "weekly-growth-evaluation-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO weekly_growth_objective_evaluations(
                    evaluation_id,relation_id,week_key,objective_id,
                    run_context,state_horizon,result_state,status,live_active,
                    carried_forward,historical,plan_json,growth_state_json,
                    prior_weekly_result_json,result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    plan["week_key"],
                    decision["objective_id"],
                    run_context,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    (
                        None
                        if decision["live_active"] is None
                        else int(decision["live_active"])
                    ),
                    int(decision["carried_forward"]),
                    int(plan["historical"]),
                    _json(plan),
                    _json(growth),
                    _json(prior),
                    _json(result),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    state_horizon,
                ),
            )
            row = con.execute(
                """
                SELECT * FROM weekly_growth_objective_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()

        item = self._evaluation_item(row)
        item["weekly_objective"] = (
            self._stored_objective(relation_id, plan["week_key"])
            if decision["objective_id"] is not None
            else None
        )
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
                SELECT * FROM weekly_growth_objective_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._evaluation_item(row)
        manifest = item["source_manifest"]
        expected_source_hash = self._source_hash(
            manifest,
            item["result"],
        )
        expected_fingerprint = self._fingerprint(
            manifest,
            item["metadata"],
        )
        errors: list[str] = []

        checks = {
            "relation_id": item["relation_id"],
            "run_context": item["run_context"],
            "state_horizon": item["state_horizon"],
            "weekly_plan": item["weekly_plan"],
            "growth_state": item["growth_state"],
            "prior_weekly_result": item["prior_weekly_result"],
        }
        for key, expected in checks.items():
            if manifest.get(key) != expected:
                errors.append(key + "_mismatch")

        if item["week_key"] != item["weekly_plan"]["week_key"]:
            errors.append("week_key_mismatch")
        if item["historical"] != item["weekly_plan"]["historical"]:
            errors.append("historical_mismatch")
        if item["result"].get("result_state") != item["result_state"]:
            errors.append("result_state_mismatch")
        if item["result"].get("status") != item["status"]:
            errors.append("status_mismatch")
        if (
            item["result"].get("live_objective_active")
            != item["live_active"]
        ):
            errors.append("live_active_mismatch")
        if (
            bool(item["result"].get("same_week_objective_carried_forward"))
            != item["carried_forward"]
        ):
            errors.append("carried_forward_mismatch")
        if item["result"].get("objective_id") != item["objective_id"]:
            errors.append("objective_id_mismatch")

        if item["objective_id"] is not None:
            stored = self._stored_objective(
                item["relation_id"],
                item["week_key"],
            )
            if stored is None:
                errors.append("stored_objective_missing")
            else:
                if stored["objective_id"] != item["objective_id"]:
                    errors.append("stored_objective_id_mismatch")
                # A contradiction receipt deliberately records the proposed
                # conflicting plan without changing the installed objective.
                # Verify its scope, identity and both hashes as usual; only
                # this non-active, non-carried contradiction can differ.
                preserved_conflict = (
                    item["status"] == "CONTRADICTION_PRESERVED"
                    and item["result_state"] == "CONTRADICTORY_WEEKLY_GROWTH_OBJECTIVE"
                    and item["live_active"] is None
                    and not item["carried_forward"]
                )
                if not self._plan_matches_stored(
                    item["weekly_plan"],
                    stored,
                ) and not preserved_conflict:
                    errors.append("stored_objective_plan_mismatch")
                if stored["source_manifest_sha256"] != _sha(
                    self._objective_core(stored["plan"])
                ):
                    errors.append("stored_objective_hash_mismatch")

        if item["source_manifest_sha256"] != expected_source_hash:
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

    def current_objective(
        self,
        relation_id: str,
        *,
        week_key: str | None = None,
    ) -> dict[str, Any] | None:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        if week_key:
            week_key = self._clean(week_key, 40)
            if not _WEEK_RE.match(week_key):
                raise ValueError(ERROR + ": week_key is invalid")
            return self._stored_objective(relation_id, week_key)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM weekly_growth_objectives
                WHERE relation_id=?
                ORDER BY window_start DESC,week_key DESC
                LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["plan"] = json.loads(item.pop("plan_json"))
        item["schema"] = SCHEMA
        return item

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
        week_key_clean = self._clean(week_key, 40) if week_key else ""
        if week_key_clean and not _WEEK_RE.match(week_key_clean):
            raise ValueError(ERROR + ": week_key is invalid")

        with self.store.connect() as con:
            if week_key_clean:
                rows = con.execute(
                    """
                    SELECT * FROM weekly_growth_objective_evaluations
                    WHERE relation_id=? AND week_key=?
                    ORDER BY state_horizon DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, week_key_clean, limit),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT * FROM weekly_growth_objective_evaluations
                    WHERE relation_id=?
                    ORDER BY state_horizon DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, limit),
                ).fetchall()
        return [self._evaluation_item(row) for row in rows]
