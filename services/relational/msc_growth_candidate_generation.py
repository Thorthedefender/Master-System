"""CAP-170 Learning Thor growth candidate generation.

Growth Learning / Candidate Generator turns source-backed Thor state and weekly
context into a deterministic candidate list before scoring or objective
selection.

Source fixtures establish that candidate generation still runs when there is no
fresh relationship packet. Examples include:
- Ordinary-life autonomy / work-day continuity
- Observe weekly band consolidation without intervention
- Morning self-state telemetry if naturally available
- Hold operating point / measure -> match-hold -> measure
- Epistemic bias lockout / keep desire separate from evidence
- Localize new negatives instead of globalizing the system

CAP-170 does not score, rank, select, or run Sirius tests. Those belong to
downstream transactions. Missing/ambiguous context cannot manufacture a
candidate. Historical-only context cannot become a live candidate.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-GROWTH-CANDIDATE-GENERATION-1.0"
ERROR = "MSC-GROWTH-CANDIDATE-001"

VALID_RUN_CONTEXTS = {"MORNING", "REVIEW"}
VALID_CONTEXT_KINDS = {"THOR_STATE", "WEEKLY_CONTEXT"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}

CANDIDATE_TEMPLATES = {
    "ORDINARY_LIFE_CONTINUITY": {
        "title": "Ordinary-life autonomy / work-day continuity",
        "action": (
            "Continue ordinary-life work/home functioning without requiring "
            "relationship movement."
        ),
    },
    "WEEKLY_BAND_CONSOLIDATION_OBSERVATION": {
        "title": "Observe weekly band consolidation without intervention",
        "action": (
            "Carry the active weekly consolidation objective and observe "
            "natural behavior without manufacturing interaction."
        ),
    },
    "SELF_STATE_TELEMETRY": {
        "title": "Morning self-state telemetry if naturally available",
        "action": (
            "Capture Thor self-state only if naturally available; leave "
            "missing telemetry unknown."
        ),
    },
    "HOLD_OPERATING_POINT": {
        "title": "Hold operating point / measure -> match-hold -> measure",
        "action": (
            "Maintain the current operating point, observe, match/hold, and "
            "measure before changing behavior."
        ),
    },
    "EPISTEMIC_BIAS_LOCKOUT": {
        "title": "Epistemic bias lockout / keep desire separate from evidence",
        "action": (
            "Keep desired outcomes separate from observed evidence while "
            "preserving uncertainty."
        ),
    },
    "LOCALIZE_NEGATIVES": {
        "title": "Localize new negatives instead of globalizing the system",
        "action": (
            "Route a negative observation to its local owner rather than "
            "treating it as whole-system collapse."
        ),
    },
    "SKILL_PRACTICE": {
        "title": "Practice an active Thor growth skill",
        "action": (
            "Practice the source-identified Thor skill in ordinary behavior "
            "without using counterpart outcome as the success criterion."
        ),
    },
    "RECOVERY_INTEGRATION": {
        "title": "Integrate recovery through ordinary functioning",
        "action": (
            "Continue stable, autonomy-respecting ordinary functioning after "
            "activation without forcing contact or convergence."
        ),
    },
}
VALID_OPPORTUNITY_KINDS = set(CANDIDATE_TEMPLATES) | {
    "CUSTOM_SOURCE_DEFINED"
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


class GrowthCandidateGenerationEngine:
    """Generate provenance-backed growth candidates without selecting one."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS growth_candidate_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    live_context_count INTEGER NOT NULL,
                    historical_context_count INTEGER NOT NULL,
                    active_context_count INTEGER NOT NULL,
                    unresolved_context_count INTEGER NOT NULL,
                    contradictory_context_count INTEGER NOT NULL,
                    candidate_count INTEGER NOT NULL,
                    contexts_json TEXT NOT NULL,
                    candidates_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_growth_candidate_relation
                    ON growth_candidate_evaluations(
                        relation_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _optional_bool(
        raw: dict[str, Any],
        key: str,
        index: int,
    ) -> bool | None:
        value = raw.get(key)
        if value is not None and not isinstance(value, bool):
            raise ValueError(
                ERROR + f": context {index} {key} must be boolean or null"
            )
        return value

    @classmethod
    def _normalize_context(
        cls,
        raw: Any,
        index: int,
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + f": context {index} must be an object")

        context_id = cls._clean(raw.get("context_id"), 300)
        context_kind = cls._clean(
            raw.get("context_kind"), 40
        ).upper()
        opportunity_kind = cls._clean(
            raw.get("opportunity_kind"), 80
        ).upper()
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        active = cls._optional_bool(raw, "active", index)
        relationship_probe_required = cls._optional_bool(
            raw,
            "relationship_probe_required",
            index,
        )
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)

        if not all(
            (
                context_id,
                context_kind,
                opportunity_kind,
                source_ref,
                source_horizon,
                observed_at,
            )
        ):
            raise ValueError(
                ERROR
                + f": context {index} identity/opportunity/provenance fields "
                + "are required"
            )
        if context_kind not in VALID_CONTEXT_KINDS:
            raise ValueError(
                ERROR + f": context {index} context_kind is unsupported"
            )
        if opportunity_kind not in VALID_OPPORTUNITY_KINDS:
            raise ValueError(
                ERROR
                + f": context {index} opportunity_kind is unsupported"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(
                ERROR + f": context {index} source_tier is unsupported"
            )
        if not isinstance(historical, bool):
            raise ValueError(
                ERROR + f": context {index} historical must be boolean"
            )
        if not isinstance(contradictory, bool):
            raise ValueError(
                ERROR + f": context {index} contradictory must be boolean"
            )

        custom_title = (
            cls._clean(raw.get("candidate_title"), 1200) or None
        )
        custom_action = (
            cls._clean(raw.get("action_description"), 2400) or None
        )
        if opportunity_kind == "CUSTOM_SOURCE_DEFINED":
            if not custom_title or not custom_action:
                raise ValueError(
                    ERROR
                    + f": context {index} custom candidate title/action "
                    + "are required"
                )
        elif custom_title is not None or custom_action is not None:
            raise ValueError(
                ERROR
                + f": context {index} template candidate cannot override "
                + "title/action"
            )

        return {
            "context_id": context_id,
            "context_kind": context_kind,
            "opportunity_kind": opportunity_kind,
            "active": active,
            "candidate_status": (
                cls._clean(raw.get("candidate_status"), 120) or None
            ),
            "candidate_title": custom_title,
            "action_description": custom_action,
            "relationship_probe_required": (
                relationship_probe_required
            ),
            "state_summary": (
                cls._clean(raw.get("state_summary"), 3000) or None
            ),
            "weekly_objective": (
                cls._clean(raw.get("weekly_objective"), 3000) or None
            ),
            "source_quote_or_summary": (
                cls._clean(raw.get("source_quote_or_summary"), 4000)
                or None
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    @classmethod
    def _normalize_contexts(
        cls,
        value: Any,
    ) -> list[dict[str, Any]]:
        if value is None:
            value = []
        if not isinstance(value, list):
            raise ValueError(ERROR + ": contexts must be a list")

        by_id: dict[str, dict[str, Any]] = {}
        for index, raw in enumerate(value, start=1):
            item = cls._normalize_context(raw, index)
            prior = by_id.get(item["context_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(
                        ERROR + ": conflicting duplicate context_id"
                    )
                continue
            by_id[item["context_id"]] = item

        return sorted(
            by_id.values(),
            key=lambda item: (
                item["observed_at"],
                item["context_kind"],
                item["opportunity_kind"],
                item["context_id"],
            ),
        )

    @staticmethod
    def _candidate_basis(item: dict[str, Any]) -> dict[str, Any]:
        if item["opportunity_kind"] == "CUSTOM_SOURCE_DEFINED":
            title = item["candidate_title"]
            action = item["action_description"]
        else:
            template = CANDIDATE_TEMPLATES[item["opportunity_kind"]]
            title = template["title"]
            action = template["action"]
        return {
            "opportunity_kind": item["opportunity_kind"],
            "title": title,
            "action_description": action,
        }

    @classmethod
    def _generate_candidates(
        cls,
        contexts: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        live_active = [
            item
            for item in contexts
            if not item["historical"] and item["active"] is True
        ]
        grouped: dict[str, dict[str, Any]] = {}
        for item in live_active:
            basis = cls._candidate_basis(item)
            key = hashlib.sha256(
                _json(basis).encode("utf-8")
            ).hexdigest()
            candidate = grouped.get(key)
            if candidate is None:
                candidate = {
                    "candidate_id": "growth-candidate-" + key[:24],
                    **basis,
                    "candidate_statuses": [],
                    "source_context_ids": [],
                    "source_refs": [],
                    "source_tiers": [],
                    "source_horizons": [],
                    "contradictory_source": False,
                    "relationship_probe_required": False,
                }
                grouped[key] = candidate

            candidate["source_context_ids"].append(item["context_id"])
            candidate["source_refs"].append(item["source_ref"])
            candidate["source_tiers"].append(item["source_tier"])
            candidate["source_horizons"].append(
                item["source_horizon"]
            )
            if item["candidate_status"]:
                candidate["candidate_statuses"].append(
                    item["candidate_status"]
                )
            candidate["contradictory_source"] = (
                candidate["contradictory_source"]
                or item["contradictory"]
            )
            candidate["relationship_probe_required"] = (
                candidate["relationship_probe_required"]
                or item["relationship_probe_required"] is True
            )

        candidates = []
        for candidate in grouped.values():
            for key in (
                "candidate_statuses",
                "source_context_ids",
                "source_refs",
                "source_tiers",
                "source_horizons",
            ):
                candidate[key] = sorted(set(candidate[key]))
            candidates.append(candidate)

        return sorted(
            candidates,
            key=lambda item: (
                item["opportunity_kind"],
                item["title"],
                item["candidate_id"],
            ),
        )

    @classmethod
    def _decision(
        cls,
        contexts: list[dict[str, Any]],
    ) -> dict[str, Any]:
        live = [item for item in contexts if not item["historical"]]
        historical = [item for item in contexts if item["historical"]]
        active = [
            item for item in live if item["active"] is True
        ]
        unresolved = [
            item for item in live if item["active"] is None
        ]
        contradictory = [
            item for item in live if item["contradictory"]
        ]
        candidates = cls._generate_candidates(contexts)

        if not contexts:
            result_state = "UNKNOWN_NO_GROWTH_CANDIDATE_CONTEXT"
            status = "UNKNOWN_NO_DATA"
        elif not live:
            result_state = "HISTORICAL_GROWTH_CANDIDATE_CONTEXT_ONLY"
            status = "HISTORICAL_ONLY"
        elif candidates and contradictory:
            result_state = "GROWTH_CANDIDATES_GENERATED_WITH_CONTRADICTIONS"
            status = "CONTRADICTION_PRESERVED"
        elif contradictory:
            result_state = "CONTRADICTORY_GROWTH_CANDIDATE_CONTEXT"
            status = "CONTRADICTION_PRESERVED"
        elif candidates:
            result_state = "GROWTH_CANDIDATES_GENERATED"
            status = "GENERATED"
        else:
            result_state = "NO_ACTIVE_GROWTH_CANDIDATES"
            status = "NO_OP"

        return {
            "result_state": result_state,
            "status": status,
            "live_contexts": live,
            "historical_contexts": historical,
            "active_contexts": active,
            "unresolved_contexts": unresolved,
            "contradictory_contexts": contradictory,
            "candidates": candidates,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-170",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": [
                "C02",
                "C03",
                "GE_Cold_Start_Regression_Run_02_2026-09-13",
                "GE_Synthetic_Cold_Start_Test_2026-09-16",
            ],
            "work_type": "LEARNING LOOP",
            "owner": "Growth Learning/Candidate Generator",
            "foundation_transactions": [13],
            "authority": "THOR_SIDE_ONLY",
            "run_contexts": ["MORNING", "REVIEW"],
            "candidate_generation_runs_without_fresh_relationship_source": True,
            "missing_thor_telemetry_is_fabricated": False,
            "weekly_context_can_carry_forward": True,
            "historical_only_context_generates_live_candidate": False,
            "inactive_context_generates_candidate": False,
            "unresolved_context_generates_candidate": False,
            "numeric_candidate_score_invented": False,
            "candidate_rank_invented": False,
            "winner_selected_here": False,
            "candidate_competition_owner": (
                "CAP-171 / transaction 181 / Decision Engine"
            ),
            "sirius_tests_adjudicated_here": False,
            "sirius_owner_transactions": [182, 183, 184, 185],
            "thor_state_equals_ellie_state": False,
            "candidate_implies_counterpart_desire": False,
            "candidate_implies_relationship_movement": False,
            "candidate_implies_selection": False,
            "candidate_implies_enactment": False,
            "candidate_implies_consent": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_ellie_state": False,
            "evaluation_mutates_relationship_wall": False,
            "evaluation_mutates_gates": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "cap_171_candidate_competition_implemented_here": False,
            "cap_172_sirius_independent_benefit_implemented_here": False,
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
        item["contexts"] = json.loads(item.pop("contexts_json"))
        item["candidates"] = json.loads(item.pop("candidates_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Candidate Generator"
        item["source_evidence_mutated"] = False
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
        contexts: list[dict[str, Any]],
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

        normalized = self._normalize_contexts(contexts)
        decision = self._decision(normalized)
        metadata = self._metadata()
        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "candidate_count": len(decision["candidates"]),
            "candidate_ids": [
                item["candidate_id"]
                for item in decision["candidates"]
            ],
            "scoring_performed": False,
            "ranking_performed": False,
            "winner_selected": False,
            "candidate_competition_adjudicated": False,
            "sirius_tests_adjudicated": False,
            "ellie_state_inferred": False,
            "relationship_wall_motion_performed": False,
            "gate_motion_performed": False,
            "consent_change_performed": False,
            "calibration_change_performed": False,
        }
        source_manifest = {
            "relation_id": relation_id,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "contexts": normalized,
            "source_contract": {
                "candidate_generator_owned_by_growth_learning": True,
                "reads_thor_state_and_weekly_context": True,
                "morning_and_review_supported": True,
                "generation_runs_without_fresh_relationship_source": True,
                "weekly_context_may_carry_forward": True,
                "missing_telemetry_stays_unknown": True,
                "active_source_context_required_for_candidate": True,
                "historical_only_context_cannot_create_live_candidate": True,
                "candidate_generation_precedes_scoring": True,
                "candidate_generation_precedes_selection": True,
                "cap_171_owns_scoring_and_selection": True,
                "sirius_tests_remain_separate": True,
                "numeric_score_not_generated_here": True,
                "rank_not_generated_here": True,
                "winner_not_generated_here": True,
                "thor_state_is_not_ellie_state": True,
                "candidate_cannot_move_ellie_wall": True,
                "candidate_cannot_redefine_gates_or_consent": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM growth_candidate_evaluations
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

        evaluation_id = "growth-candidate-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO growth_candidate_evaluations(
                    evaluation_id,relation_id,run_context,state_horizon,
                    result_state,status,live_context_count,
                    historical_context_count,active_context_count,
                    unresolved_context_count,contradictory_context_count,
                    candidate_count,contexts_json,candidates_json,
                    result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    run_context,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    len(decision["live_contexts"]),
                    len(decision["historical_contexts"]),
                    len(decision["active_contexts"]),
                    len(decision["unresolved_contexts"]),
                    len(decision["contradictory_contexts"]),
                    len(decision["candidates"]),
                    _json(normalized),
                    _json(decision["candidates"]),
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
                SELECT * FROM growth_candidate_evaluations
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
                SELECT * FROM growth_candidate_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        decision = self._decision(item["contexts"])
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
        if manifest.get("contexts") != item["contexts"]:
            errors.append("contexts_payload_mismatch")
        if item["candidates"] != decision["candidates"]:
            errors.append("candidates_payload_mismatch")

        decision_checks = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "candidate_count": len(decision["candidates"]),
        }
        for key, expected in decision_checks.items():
            if key == "candidate_count":
                actual = item[key]
            else:
                actual = item[key]
            if actual != expected:
                errors.append(key + "_mismatch")

        result_checks = {
            "result_state": item["result_state"],
            "status": item["status"],
            "candidate_count": item["candidate_count"],
            "candidate_ids": [
                candidate["candidate_id"]
                for candidate in item["candidates"]
            ],
        }
        for key, expected in result_checks.items():
            if item["result"].get(key) != expected:
                errors.append("result_payload_" + key + "_mismatch")

        count_checks = {
            "live_context_count": len(decision["live_contexts"]),
            "historical_context_count": len(
                decision["historical_contexts"]
            ),
            "active_context_count": len(
                decision["active_contexts"]
            ),
            "unresolved_context_count": len(
                decision["unresolved_contexts"]
            ),
            "contradictory_context_count": len(
                decision["contradictory_contexts"]
            ),
        }
        for key, expected in count_checks.items():
            if item[key] != expected:
                errors.append(key + "_mismatch")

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
                SELECT * FROM growth_candidate_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        return [self._item(row) for row in rows]
