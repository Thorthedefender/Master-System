"""CAP-171 Learning Thor candidate competition / objective selection.

Decision Engine / Objective Selector consumes a source-backed candidate list,
candidate scores, and upstream Sirius eligibility. It compares candidates only
after CAP-170 has generated them.

Canonical score when source components are available:
    current_relevance
  + independent_thor_value
  + evidence_strength
  + actionability
  - relationship_probing_risk

The source can also provide an already-derived score when component detail is
not recoverable. CAP-171 preserves that score rather than inventing missing
components. When both are supplied they must agree; disagreement is preserved
as a contradiction and no winner is selected.

Sirius tests are inputs here, not adjudicated here. Transactions 182-185 own
the independent-benefit, relationship-enabling, compatibility, and
self-erasure tests. A tie at the top is not broken by invented heuristics.

Selection never executes the objective automatically and never mutates source
evidence, counterpart state, relationship walls, gates, consent, calibration,
or CAP-170 candidate receipts.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-GROWTH-CANDIDATE-COMPETITION-1.0"
ERROR = "MSC-GROWTH-COMPETITION-001"

VALID_RUN_CONTEXTS = {"MORNING", "REVIEW"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}
SCORE_COMPONENTS = (
    "current_relevance",
    "independent_thor_value",
    "evidence_strength",
    "actionability",
    "relationship_probing_risk",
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


class GrowthCandidateCompetitionEngine:
    """Compare source-scored, Sirius-filtered growth candidates."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS candidate_competition_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    selected_candidate_id TEXT,
                    selected_candidate_title TEXT,
                    selected_score REAL,
                    live_candidate_count INTEGER NOT NULL,
                    historical_candidate_count INTEGER NOT NULL,
                    eligible_candidate_count INTEGER NOT NULL,
                    unresolved_candidate_count INTEGER NOT NULL,
                    contradictory_candidate_count INTEGER NOT NULL,
                    candidates_json TEXT NOT NULL,
                    ranking_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_candidate_competition_relation
                    ON candidate_competition_evaluations(
                        relation_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _number(
        value: Any,
        *,
        name: str,
        minimum: float,
        maximum: float,
        allow_none: bool = False,
    ) -> float | None:
        if value is None and allow_none:
            return None
        if isinstance(value, bool):
            raise ValueError(ERROR + f": {name} must be numeric")
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(ERROR + f": {name} must be numeric") from exc
        if not math.isfinite(number):
            raise ValueError(ERROR + f": {name} must be finite")
        if not minimum <= number <= maximum:
            raise ValueError(
                ERROR
                + f": {name} must be between {minimum:g} and {maximum:g}"
            )
        return number

    @classmethod
    def _score_components(
        cls,
        raw: dict[str, Any],
        index: int,
    ) -> dict[str, float] | None:
        components = raw.get("score_components")
        if components is None:
            return None
        if not isinstance(components, dict):
            raise ValueError(
                ERROR + f": candidate {index} score_components must be object"
            )
        missing = [key for key in SCORE_COMPONENTS if key not in components]
        extra = [key for key in components if key not in SCORE_COMPONENTS]
        if missing or extra:
            raise ValueError(
                ERROR
                + f": candidate {index} score_components must contain exactly "
                + ", ".join(SCORE_COMPONENTS)
            )
        return {
            key: cls._number(
                components[key],
                name=f"candidate {index} score_components.{key}",
                minimum=0,
                maximum=5,
            )
            for key in SCORE_COMPONENTS
        }

    @staticmethod
    def _computed_score(
        components: dict[str, float] | None,
    ) -> float | None:
        if components is None:
            return None
        return (
            components["current_relevance"]
            + components["independent_thor_value"]
            + components["evidence_strength"]
            + components["actionability"]
            - components["relationship_probing_risk"]
        )

    @classmethod
    def _normalize_candidate(
        cls,
        raw: Any,
        index: int,
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + f": candidate {index} must be an object")

        candidate_id = cls._clean(raw.get("candidate_id"), 300)
        title = cls._clean(raw.get("title"), 1200)
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)
        sirius_eligible = raw.get("sirius_eligible")

        if not all(
            (
                candidate_id,
                title,
                source_ref,
                source_horizon,
                observed_at,
            )
        ):
            raise ValueError(
                ERROR
                + f": candidate {index} identity/provenance fields are required"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(
                ERROR + f": candidate {index} source_tier is unsupported"
            )
        if not isinstance(historical, bool):
            raise ValueError(
                ERROR + f": candidate {index} historical must be boolean"
            )
        if not isinstance(contradictory, bool):
            raise ValueError(
                ERROR + f": candidate {index} contradictory must be boolean"
            )
        if sirius_eligible is not None and not isinstance(
            sirius_eligible,
            bool,
        ):
            raise ValueError(
                ERROR
                + f": candidate {index} sirius_eligible must be boolean or null"
            )

        source_score = cls._number(
            raw.get("source_score"),
            name=f"candidate {index} source_score",
            minimum=-5,
            maximum=20,
            allow_none=True,
        )
        components = cls._score_components(raw, index)
        computed_score = cls._computed_score(components)
        score_matches_components = (
            None
            if source_score is None or computed_score is None
            else abs(source_score - computed_score) <= 1e-9
        )
        score_conflict = score_matches_components is False

        sirius_result_refs = raw.get("sirius_result_refs") or []
        if not isinstance(sirius_result_refs, list):
            raise ValueError(
                ERROR
                + f": candidate {index} sirius_result_refs must be a list"
            )
        normalized_refs = sorted(
            {
                cls._clean(value, 2000)
                for value in sirius_result_refs
                if cls._clean(value, 2000)
            }
        )

        return {
            "candidate_id": candidate_id,
            "title": title,
            "candidate_status": (
                cls._clean(raw.get("candidate_status"), 160) or None
            ),
            "action_description": (
                cls._clean(raw.get("action_description"), 3000) or None
            ),
            "selection_basis": (
                cls._clean(raw.get("selection_basis"), 4000) or None
            ),
            "source_score": source_score,
            "score_components": components,
            "computed_score": computed_score,
            "score_matches_components": score_matches_components,
            "score_conflict": score_conflict,
            "sirius_eligible": sirius_eligible,
            "sirius_result_refs": normalized_refs,
            "sirius_summary": (
                cls._clean(raw.get("sirius_summary"), 4000) or None
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "source_quote_or_summary": (
                cls._clean(raw.get("source_quote_or_summary"), 4000)
                or None
            ),
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    @classmethod
    def _normalize_candidates(
        cls,
        value: Any,
    ) -> list[dict[str, Any]]:
        if value is None:
            value = []
        if not isinstance(value, list):
            raise ValueError(ERROR + ": candidates must be a list")

        by_id: dict[str, dict[str, Any]] = {}
        for index, raw in enumerate(value, start=1):
            item = cls._normalize_candidate(raw, index)
            prior = by_id.get(item["candidate_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(
                        ERROR + ": conflicting duplicate candidate_id"
                    )
                continue
            by_id[item["candidate_id"]] = item

        return sorted(
            by_id.values(),
            key=lambda item: (
                item["observed_at"],
                item["candidate_id"],
            ),
        )

    @classmethod
    def _decision(
        cls,
        candidates: list[dict[str, Any]],
    ) -> dict[str, Any]:
        live = [item for item in candidates if not item["historical"]]
        historical = [item for item in candidates if item["historical"]]
        contradictory = [
            item
            for item in live
            if item["contradictory"] or item["score_conflict"]
        ]
        unresolved = [
            item
            for item in live
            if (
                item["sirius_eligible"] is None
                or (
                    item["sirius_eligible"] is True
                    and item["source_score"] is None
                )
            )
        ]
        eligible = [
            item
            for item in live
            if (
                item["sirius_eligible"] is True
                and item["source_score"] is not None
                and item not in contradictory
                and item not in unresolved
            )
        ]
        ineligible = [
            item
            for item in live
            if item["sirius_eligible"] is False
        ]

        ranking = sorted(
            [
                {
                    "candidate_id": item["candidate_id"],
                    "title": item["title"],
                    "candidate_status": item["candidate_status"],
                    "score": item["source_score"],
                    "source_tier": item["source_tier"],
                    "sirius_eligible": True,
                }
                for item in eligible
            ],
            key=lambda item: (
                -float(item["score"]),
                item["candidate_id"],
            ),
        )

        top_tied_ids: list[str] = []
        selected = None
        if ranking:
            top_score = float(ranking[0]["score"])
            top_tied_ids = [
                item["candidate_id"]
                for item in ranking
                if abs(float(item["score"]) - top_score) <= 1e-9
            ]
            if len(top_tied_ids) == 1:
                selected = next(
                    item
                    for item in eligible
                    if item["candidate_id"] == top_tied_ids[0]
                )

        if not candidates:
            result_state = "UNKNOWN_NO_CANDIDATE_COMPETITION_DATA"
            status = "UNKNOWN_NO_DATA"
            selected = None
        elif not live:
            result_state = "HISTORICAL_CANDIDATE_COMPETITION_RECEIPT_ONLY"
            status = "HISTORICAL_ONLY"
            selected = None
        elif contradictory:
            result_state = "CONTRADICTORY_CANDIDATE_COMPETITION"
            status = "CONTRADICTION_PRESERVED"
            selected = None
        elif unresolved:
            result_state = "UNKNOWN_CANDIDATE_COMPETITION"
            status = "UNKNOWN_PARTIAL_DATA"
            selected = None
        elif not eligible:
            result_state = "NO_SIRIUS_ELIGIBLE_CANDIDATE"
            status = "NO_OP"
            selected = None
        elif len(top_tied_ids) > 1:
            result_state = "AMBIGUOUS_TOP_CANDIDATE_TIE"
            status = "OWNER_REVIEW_REQUIRED"
            selected = None
        else:
            result_state = "CANDIDATE_OBJECTIVE_SELECTED"
            status = "SELECTED"

        return {
            "result_state": result_state,
            "status": status,
            "live_candidates": live,
            "historical_candidates": historical,
            "contradictory_candidates": contradictory,
            "unresolved_candidates": unresolved,
            "eligible_candidates": eligible,
            "ineligible_candidates": ineligible,
            "ranking": ranking,
            "top_tied_candidate_ids": top_tied_ids,
            "selected": selected,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-171",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": [
                "C02",
                "C03",
                "GE_Cold_Start_Regression_Run_02_2026-09-13",
            ],
            "work_type": "ANALYTICS",
            "owner": "Decision Engine/Objective Selector",
            "foundation_transactions": [13, 180],
            "authority": "DECISION_ENGINE_OWNED_DERIVED_STATE",
            "run_contexts": ["MORNING", "REVIEW"],
            "canonical_score_formula": (
                "current_relevance + independent_thor_value + "
                "evidence_strength + actionability - "
                "relationship_probing_risk"
            ),
            "score_component_range": "0..5",
            "source_score_range": "-5..20",
            "missing_components_are_invented": False,
            "source_score_can_be_replayed_without_missing_components": True,
            "component_score_mismatch_is_contradiction": True,
            "sirius_tests_adjudicated_here": False,
            "sirius_owner_transactions": [182, 183, 184, 185],
            "unknown_sirius_state_is_assumed_pass": False,
            "tie_breaker_invented": False,
            "selected_objective_executes_automatically": False,
            "owner_review_required": True,
            "source_tier_upgraded": False,
            "raw_evidence_rewritten": False,
            "candidate_generation_implemented_here": False,
            "candidate_generation_owner": "CAP-170 / transaction 180",
            "candidate_implies_counterpart_desire": False,
            "selection_implies_relationship_movement": False,
            "selection_implies_relationship_selection": False,
            "selection_implies_enactment": False,
            "selection_implies_consent": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_cap_170_receipt": False,
            "evaluation_mutates_ellie_state": False,
            "evaluation_mutates_relationship_wall": False,
            "evaluation_mutates_gates": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "cap_172_sirius_independent_benefit_implemented_here": False,
            "cap_173_sirius_relationship_enabling_implemented_here": False,
            "cap_174_sirius_compatibility_implemented_here": False,
            "cap_175_sirius_self_erasure_implemented_here": False,
            "cap_176_weekly_objective_implemented_here": False,
        }

    @staticmethod
    def _source_hash(
        source_manifest: dict[str, Any],
        result: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest": source_manifest,
                    "result": result,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _fingerprint(
        source_hash: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_hash,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["candidates"] = json.loads(item.pop("candidates_json"))
        item["ranking"] = json.loads(item.pop("ranking_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Decision Engine/Objective Selector"
        item["source_evidence_mutated"] = False
        item["cap_170_receipt_mutated"] = False
        item["ellie_state_mutated"] = False
        item["relationship_wall_mutated"] = False
        item["gates_mutated"] = False
        item["consent_mutated"] = False
        item["calibration_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        run_context: str,
        state_horizon: str,
        candidates: list[dict[str, Any]],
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

        normalized = self._normalize_candidates(candidates)
        decision = self._decision(normalized)
        selected = decision["selected"]
        metadata = self._metadata()

        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "ranking": decision["ranking"],
            "top_tied_candidate_ids": decision[
                "top_tied_candidate_ids"
            ],
            "selected_candidate_id": (
                selected["candidate_id"] if selected else None
            ),
            "selected_candidate_title": (
                selected["title"] if selected else None
            ),
            "selected_score": (
                selected["source_score"] if selected else None
            ),
            "selected_candidate_status": (
                selected["candidate_status"] if selected else None
            ),
            "selected_source_tier": (
                selected["source_tier"] if selected else None
            ),
            "selected_selection_basis": (
                selected["selection_basis"] if selected else None
            ),
            "owner_review_required": bool(selected)
            or decision["status"] == "OWNER_REVIEW_REQUIRED",
            "automatic_execution": False,
            "candidate_generation_performed": False,
            "sirius_tests_adjudicated": False,
            "source_tier_upgraded": False,
            "raw_evidence_rewritten": False,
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
            "candidates": normalized,
            "source_contract": {
                "objective_selector_owned_by_decision_engine": True,
                "candidate_generation_precedes_competition": True,
                "candidate_scores_and_sirius_are_inputs": True,
                "canonical_score_formula": metadata[
                    "canonical_score_formula"
                ],
                "missing_score_components_are_not_invented": True,
                "source_score_can_be_replayed_without_components": True,
                "components_validate_source_score_when_present": True,
                "unknown_sirius_state_remains_unresolved": True,
                "sirius_tests_are_not_adjudicated_here": True,
                "top_score_tie_is_not_broken_by_invented_rule": True,
                "selection_requires_complete_live_competition": True,
                "historical_only_candidates_cannot_win_live": True,
                "derived_output_cannot_upgrade_source_tier": True,
                "raw_evidence_is_immutable": True,
                "selection_does_not_execute_automatically": True,
                "cap_170_receipt_is_not_mutated": True,
                "selection_does_not_move_ellie_wall": True,
                "selection_does_not_create_relationship_selection": True,
                "selection_does_not_redefine_gates_or_consent": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM candidate_competition_evaluations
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
                    ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "candidate-competition-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO candidate_competition_evaluations(
                    evaluation_id,relation_id,run_context,state_horizon,
                    result_state,status,selected_candidate_id,
                    selected_candidate_title,selected_score,
                    live_candidate_count,historical_candidate_count,
                    eligible_candidate_count,unresolved_candidate_count,
                    contradictory_candidate_count,candidates_json,
                    ranking_json,result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    run_context,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    selected["candidate_id"] if selected else None,
                    selected["title"] if selected else None,
                    selected["source_score"] if selected else None,
                    len(decision["live_candidates"]),
                    len(decision["historical_candidates"]),
                    len(decision["eligible_candidates"]),
                    len(decision["unresolved_candidates"]),
                    len(decision["contradictory_candidates"]),
                    _json(normalized),
                    _json(decision["ranking"]),
                    _json(result),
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
                SELECT * FROM candidate_competition_evaluations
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
                SELECT * FROM candidate_competition_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        decision = self._decision(item["candidates"])
        selected = decision["selected"]
        expected_source_hash = self._source_hash(
            item["source_manifest"],
            item["result"],
        )
        expected_fingerprint = self._fingerprint(
            expected_source_hash,
            item["metadata"],
        )
        errors: list[str] = []
        manifest = item["source_manifest"]

        identity_checks = {
            "relation_id": item["relation_id"],
            "run_context": item["run_context"],
            "state_horizon": item["state_horizon"],
        }
        for key, expected in identity_checks.items():
            if manifest.get(key) != expected:
                errors.append(key + "_mismatch")
        if manifest.get("candidates") != item["candidates"]:
            errors.append("candidates_payload_mismatch")

        expected_selected_id = (
            selected["candidate_id"] if selected else None
        )
        expected_selected_title = selected["title"] if selected else None
        expected_selected_score = (
            selected["source_score"] if selected else None
        )
        row_checks = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "selected_candidate_id": expected_selected_id,
            "selected_candidate_title": expected_selected_title,
            "selected_score": expected_selected_score,
        }
        for key, expected in row_checks.items():
            if item[key] != expected:
                errors.append(key + "_mismatch")

        result_checks = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "ranking": decision["ranking"],
            "top_tied_candidate_ids": decision[
                "top_tied_candidate_ids"
            ],
            "selected_candidate_id": expected_selected_id,
            "selected_candidate_title": expected_selected_title,
            "selected_score": expected_selected_score,
        }
        for key, expected in result_checks.items():
            if item["result"].get(key) != expected:
                errors.append("result_payload_" + key + "_mismatch")

        count_checks = {
            "live_candidate_count": len(decision["live_candidates"]),
            "historical_candidate_count": len(
                decision["historical_candidates"]
            ),
            "eligible_candidate_count": len(
                decision["eligible_candidates"]
            ),
            "unresolved_candidate_count": len(
                decision["unresolved_candidates"]
            ),
            "contradictory_candidate_count": len(
                decision["contradictory_candidates"]
            ),
        }
        for key, expected in count_checks.items():
            if item[key] != expected:
                errors.append(key + "_mismatch")

        if item["ranking"] != decision["ranking"]:
            errors.append("ranking_mismatch")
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
                SELECT * FROM candidate_competition_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()

        return [self._item(row) for row in rows]
