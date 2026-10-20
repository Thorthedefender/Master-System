"""CAP-169 Learning Thor skill automaticity progression.

Growth Learning owns the progression loop:
attempt -> behavior observation -> cross-context transfer -> stage promotion.

The skill-state chain is:
UNKNOWN -> LEARNING -> OPERATIONAL -> GENERALIZED -> AUTOMATIC.

This engine does not invent a numeric repetition threshold. Repeated success,
cross-context transfer, and spontaneous execution must be source-classified
qualitative evidence. At most one stage may be promoted per evaluation.

Growth Engine assistance is useful progress, but engine-assisted execution does
not by itself establish spontaneous AUTOMATIC behavior. Historical-only
evidence cannot promote the live state. Thor-side learning cannot mutate or
infer Ellie-side relationship state, selection, enactment, gates, consent, or
calibration.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-SKILL-AUTOMATICITY-PROGRESSION-1.0"
ERROR = "MSC-SKILL-AUTOMATICITY-001"

SKILL_STATE_ORDER = [
    "UNKNOWN",
    "LEARNING",
    "OPERATIONAL",
    "GENERALIZED",
    "AUTOMATIC",
]
VALID_SKILL_STATES = set(SKILL_STATE_ORDER)
VALID_SIGNAL_KINDS = {
    "BEHAVIOR_EPISODE",
    "SKILL_OBSERVATION",
    "LEARNING_REVIEW",
}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}
VALID_SUPPORT_SOURCES = {
    "NONE",
    "SELF_GENERATED",
    "GROWTH_ENGINE",
    "FRIEND",
    "ELLIE",
    "OTHER_EXTERNAL",
    "MULTIPLE",
    "UNKNOWN",
}
VALID_ENGINE_EXPOSURE = {
    "GENERATED",
    "DISPLAYED",
    "ACKNOWLEDGED",
    "BEHAVIORALLY_LINKED",
    "UNKNOWN",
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


class SkillAutomaticityProgressionEngine:
    """Persist governed Thor-side automaticity progression receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS skill_automaticity_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    skill_id TEXT NOT NULL,
                    skill_name TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    prior_skill_state TEXT NOT NULL,
                    resulting_skill_state TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    promotion_applied INTEGER NOT NULL,
                    live_episode_count INTEGER NOT NULL,
                    historical_episode_count INTEGER NOT NULL,
                    contradictory_episode_count INTEGER NOT NULL,
                    unresolved_episode_count INTEGER NOT NULL,
                    episodes_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_skill_automaticity_relation
                    ON skill_automaticity_evaluations(
                        relation_id,skill_id,created_at DESC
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
                ERROR + f": episode {index} {key} must be boolean or null"
            )
        return value

    @classmethod
    def _normalize_episode(
        cls,
        raw: Any,
        index: int,
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + f": episode {index} must be an object")

        episode_id = cls._clean(raw.get("episode_id"), 300)
        signal_kind = cls._clean(raw.get("signal_kind"), 40).upper()
        context_id = cls._clean(raw.get("context_id"), 300)
        support_source = cls._clean(
            raw.get("support_source") or "UNKNOWN",
            40,
        ).upper()
        engine_exposure = cls._clean(
            raw.get("engine_exposure") or "UNKNOWN",
            40,
        ).upper()
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)

        attempt_observed = cls._optional_bool(
            raw, "attempt_observed", index
        )
        behavior_observed = cls._optional_bool(
            raw, "behavior_observed", index
        )
        successful_behavior = cls._optional_bool(
            raw, "successful_behavior", index
        )
        repeated_success_observed = cls._optional_bool(
            raw, "repeated_success_observed", index
        )
        cross_context_transfer_observed = cls._optional_bool(
            raw, "cross_context_transfer_observed", index
        )
        spontaneous_execution_observed = cls._optional_bool(
            raw, "spontaneous_execution_observed", index
        )
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)

        if not all(
            (
                episode_id,
                signal_kind,
                context_id,
                source_ref,
                source_horizon,
                observed_at,
            )
        ):
            raise ValueError(
                ERROR
                + f": episode {index} identity/context/provenance fields "
                + "are required"
            )
        if signal_kind not in VALID_SIGNAL_KINDS:
            raise ValueError(
                ERROR + f": episode {index} signal_kind is unsupported"
            )
        if support_source not in VALID_SUPPORT_SOURCES:
            raise ValueError(
                ERROR + f": episode {index} support_source is unsupported"
            )
        if engine_exposure not in VALID_ENGINE_EXPOSURE:
            raise ValueError(
                ERROR + f": episode {index} engine_exposure is unsupported"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(
                ERROR + f": episode {index} source_tier is unsupported"
            )
        if not isinstance(historical, bool):
            raise ValueError(
                ERROR + f": episode {index} historical must be boolean"
            )
        if not isinstance(contradictory, bool):
            raise ValueError(
                ERROR + f": episode {index} contradictory must be boolean"
            )

        return {
            "episode_id": episode_id,
            "signal_kind": signal_kind,
            "context_id": context_id,
            "attempt_observed": attempt_observed,
            "behavior_observed": behavior_observed,
            "successful_behavior": successful_behavior,
            "repeated_success_observed": repeated_success_observed,
            "cross_context_transfer_observed": (
                cross_context_transfer_observed
            ),
            "spontaneous_execution_observed": (
                spontaneous_execution_observed
            ),
            "support_source": support_source,
            "engine_exposure": engine_exposure,
            "behavior_description": (
                cls._clean(raw.get("behavior_description"), 2400)
                or None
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
    def _normalize_episodes(
        cls,
        value: Any,
    ) -> list[dict[str, Any]]:
        if value is None:
            value = []
        if not isinstance(value, list):
            raise ValueError(ERROR + ": episodes must be a list")

        by_id: dict[str, dict[str, Any]] = {}
        for index, raw in enumerate(value, start=1):
            item = cls._normalize_episode(raw, index)
            prior = by_id.get(item["episode_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(
                        ERROR + ": conflicting duplicate episode_id"
                    )
                continue
            by_id[item["episode_id"]] = item

        return sorted(
            by_id.values(),
            key=lambda item: (
                item["observed_at"],
                item["context_id"],
                item["episode_id"],
            ),
        )

    @staticmethod
    def _evidence(
        episodes: list[dict[str, Any]],
    ) -> dict[str, Any]:
        live = [item for item in episodes if not item["historical"]]
        historical = [item for item in episodes if item["historical"]]
        contradictory = [
            item for item in live if item["contradictory"]
        ]
        observer_effect_conflicts = [
            item
            for item in live
            if item["support_source"] == "GROWTH_ENGINE"
            and item["spontaneous_execution_observed"] is True
        ]
        conflict_by_id = {
            item["episode_id"]: item
            for item in contradictory + observer_effect_conflicts
        }
        conflict_episodes = [
            conflict_by_id[key] for key in sorted(conflict_by_id)
        ]
        attempt_behavior = [
            item
            for item in live
            if item["attempt_observed"] is True
            and item["behavior_observed"] is True
        ]
        repeated_success = [
            item
            for item in live
            if item["repeated_success_observed"] is True
            and item["successful_behavior"] is not False
        ]
        cross_context = [
            item
            for item in live
            if item["cross_context_transfer_observed"] is True
        ]
        spontaneous = [
            item
            for item in live
            if item["spontaneous_execution_observed"] is True
            and item["support_source"] != "GROWTH_ENGINE"
        ]
        engine_assisted_success = [
            item
            for item in live
            if item["support_source"] == "GROWTH_ENGINE"
            and (
                item["successful_behavior"] is True
                or item["repeated_success_observed"] is True
            )
        ]
        unresolved = [
            item
            for item in episodes
            if not any(
                (
                    item["attempt_observed"] is True
                    and item["behavior_observed"] is True,
                    item["repeated_success_observed"] is True,
                    item["cross_context_transfer_observed"] is True,
                    item["spontaneous_execution_observed"] is True,
                )
            )
        ]

        return {
            "live_episodes": live,
            "historical_episodes": historical,
            "contradictory_episodes": contradictory,
            "observer_effect_conflicts": observer_effect_conflicts,
            "conflict_episodes": conflict_episodes,
            "attempt_behavior_episodes": attempt_behavior,
            "repeated_success_episodes": repeated_success,
            "cross_context_episodes": cross_context,
            "spontaneous_episodes": spontaneous,
            "engine_assisted_success_episodes": engine_assisted_success,
            "unresolved_episodes": unresolved,
            "attempt_behavior_observed": bool(attempt_behavior),
            "repeated_success_observed": bool(repeated_success),
            "cross_context_transfer_observed": bool(cross_context),
            "spontaneous_execution_observed": bool(spontaneous),
            "engine_assisted_success_observed": bool(
                engine_assisted_success
            ),
        }

    @classmethod
    def _decision(
        cls,
        prior_skill_state: str,
        episodes: list[dict[str, Any]],
    ) -> dict[str, Any]:
        evidence = cls._evidence(episodes)
        live = evidence["live_episodes"]
        conflicts = evidence["conflict_episodes"]

        promotion_applied = False
        resulting_skill_state = prior_skill_state
        promotion_reason = "INSUFFICIENT_PROGRESSION_EVIDENCE"

        if not episodes:
            result_state = "UNKNOWN_NO_AUTOMATICITY_DATA"
            status = "UNKNOWN_NO_DATA"
            promotion_reason = "NO_EPISODES"
        elif not live:
            result_state = "HISTORICAL_AUTOMATICITY_RECEIPT_ONLY"
            status = "HISTORICAL_ONLY"
            promotion_reason = "HISTORICAL_ONLY"
        elif conflicts:
            result_state = "CONTRADICTORY_AUTOMATICITY_EVIDENCE"
            status = "CONTRADICTION_PRESERVED"
            promotion_reason = "CONTRADICTORY_EVIDENCE"
        elif prior_skill_state == "AUTOMATIC":
            result_state = "SKILL_ALREADY_AUTOMATIC"
            status = "OBSERVED"
            promotion_reason = "ALREADY_AUTOMATIC"
        elif prior_skill_state == "UNKNOWN":
            if evidence["attempt_behavior_observed"]:
                resulting_skill_state = "LEARNING"
                promotion_applied = True
                promotion_reason = "ATTEMPT_AND_BEHAVIOR_OBSERVED"
            result_state = (
                "SKILL_STAGE_PROMOTED"
                if promotion_applied
                else "SKILL_STAGE_HELD"
            )
            status = "OBSERVED"
        elif prior_skill_state == "LEARNING":
            if evidence["repeated_success_observed"]:
                resulting_skill_state = "OPERATIONAL"
                promotion_applied = True
                promotion_reason = "REPEATED_SUCCESS_OBSERVED"
            result_state = (
                "SKILL_STAGE_PROMOTED"
                if promotion_applied
                else "SKILL_STAGE_HELD"
            )
            status = "OBSERVED"
        elif prior_skill_state == "OPERATIONAL":
            if (
                evidence["repeated_success_observed"]
                and evidence["cross_context_transfer_observed"]
            ):
                resulting_skill_state = "GENERALIZED"
                promotion_applied = True
                promotion_reason = (
                    "REPEATED_SUCCESS_AND_CROSS_CONTEXT_TRANSFER"
                )
            result_state = (
                "SKILL_STAGE_PROMOTED"
                if promotion_applied
                else "SKILL_STAGE_HELD"
            )
            status = "OBSERVED"
        else:
            if (
                evidence["repeated_success_observed"]
                and evidence["cross_context_transfer_observed"]
                and evidence["spontaneous_execution_observed"]
            ):
                resulting_skill_state = "AUTOMATIC"
                promotion_applied = True
                promotion_reason = (
                    "REPEATED_SUCCESS_CROSS_CONTEXT_AND_SPONTANEOUS"
                )
            result_state = (
                "SKILL_STAGE_PROMOTED"
                if promotion_applied
                else "SKILL_STAGE_HELD"
            )
            status = "OBSERVED"

        return {
            **evidence,
            "result_state": result_state,
            "status": status,
            "prior_skill_state": prior_skill_state,
            "resulting_skill_state": resulting_skill_state,
            "promotion_applied": promotion_applied,
            "promotion_reason": promotion_reason,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-169",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": ["C09", "RC7"],
            "work_type": "LEARNING LOOP",
            "owner": "Growth Learning/Skill Learning",
            "foundation_transactions": [12, 178],
            "authority": "THOR_SIDE_ONLY",
            "skill_state_order": SKILL_STATE_ORDER,
            "promotion_maximum_steps_per_evaluation": 1,
            "numeric_repetition_threshold_invented": False,
            "repeated_success_must_be_source_classified": True,
            "cross_context_transfer_must_be_source_classified": True,
            "spontaneous_execution_must_be_source_classified": True,
            "historical_only_evidence_promotes_live_state": False,
            "engine_assisted_success_is_useful_progress": True,
            "engine_assisted_success_alone_proves_automaticity": False,
            "displayed_equals_read": False,
            "displayed_equals_internalized": False,
            "thor_state_equals_ellie_state": False,
            "progression_implies_counterpart_desire": False,
            "progression_implies_relationship_movement": False,
            "progression_implies_selection": False,
            "progression_implies_enactment": False,
            "progression_implies_consent": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_ellie_state": False,
            "evaluation_mutates_relationship_wall": False,
            "evaluation_mutates_gates": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "evaluation_mutates_cap_168_receipt": False,
            "cap_168_growth_skill_state_implemented_here": False,
            "cap_170_growth_candidate_generation_implemented_here": False,
            "cap_171_candidate_competition_implemented_here": False,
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
        item["promotion_applied"] = bool(item["promotion_applied"])
        item["episodes"] = json.loads(item.pop("episodes_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Skill Learning"
        item["source_evidence_mutated"] = False
        item["cap_168_receipt_mutated"] = False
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
        skill_id: str,
        skill_name: str,
        prior_skill_state: str,
        state_horizon: str,
        episodes: list[dict[str, Any]],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        skill_id = self._clean(skill_id, 300)
        skill_name = self._clean(skill_name, 600)
        prior_skill_state = self._clean(
            prior_skill_state,
            40,
        ).upper()
        state_horizon = self._clean(state_horizon, 120)
        if not all(
            (
                relation_id,
                skill_id,
                skill_name,
                prior_skill_state,
                state_horizon,
            )
        ):
            raise ValueError(
                ERROR
                + ": relation_id, skill_id, skill_name, "
                + "prior_skill_state, and state_horizon are required"
            )
        if prior_skill_state not in VALID_SKILL_STATES:
            raise ValueError(ERROR + ": prior_skill_state is unsupported")
        self.store.get_relation(relation_id)

        normalized = self._normalize_episodes(episodes)
        decision = self._decision(prior_skill_state, normalized)
        metadata = self._metadata()
        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "prior_skill_state": prior_skill_state,
            "resulting_skill_state": decision[
                "resulting_skill_state"
            ],
            "promotion_applied": decision["promotion_applied"],
            "promotion_reason": decision["promotion_reason"],
            "progression_evidence": {
                "attempt_behavior_observed": decision[
                    "attempt_behavior_observed"
                ],
                "repeated_success_observed": decision[
                    "repeated_success_observed"
                ],
                "cross_context_transfer_observed": decision[
                    "cross_context_transfer_observed"
                ],
                "spontaneous_execution_observed": decision[
                    "spontaneous_execution_observed"
                ],
                "engine_assisted_success_observed": decision[
                    "engine_assisted_success_observed"
                ],
            },
            "observer_effect_conflict_episode_ids": [
                item["episode_id"]
                for item in decision["observer_effect_conflicts"]
            ],
            "skill_state_order": SKILL_STATE_ORDER,
            "maximum_stage_advance": 1,
            "cap_168_receipt_mutated": False,
            "ellie_state_inferred": False,
            "relationship_wall_motion_performed": False,
            "gate_motion_performed": False,
            "consent_change_performed": False,
            "calibration_change_performed": False,
        }
        source_manifest = {
            "relation_id": relation_id,
            "skill_id": skill_id,
            "skill_name": skill_name,
            "prior_skill_state": prior_skill_state,
            "state_horizon": state_horizon,
            "episodes": normalized,
            "source_contract": {
                "automaticity_progression_owned_by_growth_learning": True,
                "progression_loop": (
                    "attempt -> behavior observation -> "
                    "cross-context transfer -> stage promotion"
                ),
                "skill_state_order": SKILL_STATE_ORDER,
                "maximum_stage_advance_per_evaluation": 1,
                "numeric_repetition_threshold_required": False,
                "repeated_success_is_source_classified": True,
                "cross_context_transfer_is_source_classified": True,
                "spontaneous_execution_is_source_classified": True,
                "historical_only_evidence_cannot_promote_live": True,
                "engine_assistance_does_not_prove_spontaneous_automation": True,
                "displayed_is_not_read_or_internalized": True,
                "missing_source_remains_unknown_or_hold": True,
                "contradictions_preserved": True,
                "cap_168_receipt_is_not_mutated": True,
                "thor_state_is_not_ellie_state": True,
                "progression_cannot_move_ellie_wall": True,
                "progression_cannot_redefine_gates_or_consent": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM skill_automaticity_evaluations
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

        evaluation_id = "skill-automaticity-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO skill_automaticity_evaluations(
                    evaluation_id,relation_id,skill_id,skill_name,
                    state_horizon,prior_skill_state,
                    resulting_skill_state,result_state,status,
                    promotion_applied,live_episode_count,
                    historical_episode_count,contradictory_episode_count,
                    unresolved_episode_count,episodes_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    skill_id,
                    skill_name,
                    state_horizon,
                    prior_skill_state,
                    decision["resulting_skill_state"],
                    decision["result_state"],
                    decision["status"],
                    int(decision["promotion_applied"]),
                    len(decision["live_episodes"]),
                    len(decision["historical_episodes"]),
                    len(decision["conflict_episodes"]),
                    len(decision["unresolved_episodes"]),
                    _json(normalized),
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
                SELECT * FROM skill_automaticity_evaluations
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
                SELECT * FROM skill_automaticity_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        decision = self._decision(
            item["prior_skill_state"],
            item["episodes"],
        )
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
            "skill_id": item["skill_id"],
            "skill_name": item["skill_name"],
            "prior_skill_state": item["prior_skill_state"],
            "state_horizon": item["state_horizon"],
        }
        for key, expected in identity_checks.items():
            if manifest.get(key) != expected:
                errors.append(key + "_mismatch")
        if manifest.get("episodes") != item["episodes"]:
            errors.append("episodes_payload_mismatch")

        result_checks = {
            "result_state": item["result_state"],
            "status": item["status"],
            "prior_skill_state": item["prior_skill_state"],
            "resulting_skill_state": item["resulting_skill_state"],
            "promotion_applied": item["promotion_applied"],
        }
        for key, expected in result_checks.items():
            if item["result"].get(key) != expected:
                errors.append("result_payload_" + key + "_mismatch")

        decision_checks = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "resulting_skill_state": decision[
                "resulting_skill_state"
            ],
            "promotion_applied": decision["promotion_applied"],
        }
        for key, expected in decision_checks.items():
            if item[key] != expected:
                errors.append(key + "_mismatch")

        expected_progression = {
            "attempt_behavior_observed": decision[
                "attempt_behavior_observed"
            ],
            "repeated_success_observed": decision[
                "repeated_success_observed"
            ],
            "cross_context_transfer_observed": decision[
                "cross_context_transfer_observed"
            ],
            "spontaneous_execution_observed": decision[
                "spontaneous_execution_observed"
            ],
            "engine_assisted_success_observed": decision[
                "engine_assisted_success_observed"
            ],
        }
        if (
            item["result"].get("progression_evidence")
            != expected_progression
        ):
            errors.append("progression_evidence_mismatch")

        count_checks = {
            "live_episode_count": len(decision["live_episodes"]),
            "historical_episode_count": len(
                decision["historical_episodes"]
            ),
            "contradictory_episode_count": len(
                decision["conflict_episodes"]
            ),
            "unresolved_episode_count": len(
                decision["unresolved_episodes"]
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
        skill_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))

        skill_id_clean = self._clean(skill_id, 300) if skill_id else ""
        with self.store.connect() as con:
            if skill_id_clean:
                rows = con.execute(
                    """
                    SELECT * FROM skill_automaticity_evaluations
                    WHERE relation_id=? AND skill_id=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, skill_id_clean, limit),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT * FROM skill_automaticity_evaluations
                    WHERE relation_id=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, limit),
                ).fetchall()

        return [self._item(row) for row in rows]
