"""CAP-168 Learning Thor growth skill state model.

The source skill-state vocabulary is:
UNKNOWN -> LEARNING -> OPERATIONAL -> GENERALIZED -> AUTOMATIC.

CAP-168 records and resolves source-observed Thor-side skill state from behavior
episodes / skill observations. It does NOT promote a stage from repeated
success, cross-context transfer, or Growth Engine assistance. CAP-169 owns
automaticity progression and stage promotion.

Thor skill state is never Ellie-side evidence and cannot move relationship
state, selection, enactment, gates, consent, or calibration.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-THOR-GROWTH-SKILL-STATE-1.0"
ERROR = "MSC-THOR-GROWTH-SKILL-001"

VALID_SIGNAL_KINDS = {
    "BEHAVIOR_EPISODE",
    "SELF_REPORT",
    "SKILL_OBSERVATION",
}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}
VALID_SKILL_STATES = {
    "UNKNOWN",
    "LEARNING",
    "OPERATIONAL",
    "GENERALIZED",
    "AUTOMATIC",
}
SKILL_STATE_ORDER = [
    "UNKNOWN",
    "LEARNING",
    "OPERATIONAL",
    "GENERALIZED",
    "AUTOMATIC",
]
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


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ThorGrowthSkillStateEngine:
    """Persist and resolve explicit Thor-side growth skill state."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS thor_growth_skill_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    skill_id TEXT NOT NULL,
                    skill_name TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    current_skill_state TEXT NOT NULL,
                    live_signal_count INTEGER NOT NULL,
                    historical_signal_count INTEGER NOT NULL,
                    unresolved_signal_count INTEGER NOT NULL,
                    contradictory_signal_count INTEGER NOT NULL,
                    explicit_state_signal_count INTEGER NOT NULL,
                    signals_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_thor_growth_skill_relation
                    ON thor_growth_skill_evaluations(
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
                ERROR + f": signal {index} {key} must be boolean or null"
            )
        return value

    @classmethod
    def _normalize_signal(
        cls,
        raw: Any,
        index: int,
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + f": signal {index} must be an object")

        signal_id = cls._clean(raw.get("signal_id"), 300)
        signal_kind = cls._clean(raw.get("signal_kind"), 40).upper()
        raw_state = raw.get("skill_state")
        skill_state = None
        if raw_state is not None:
            skill_state = cls._clean(raw_state, 40).upper()
            if skill_state not in VALID_SKILL_STATES:
                raise ValueError(
                    ERROR + f": signal {index} skill_state is unsupported"
                )

        support_source = cls._clean(
            raw.get("support_source") or "UNKNOWN",
            40,
        ).upper()
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)

        attempted = cls._optional_bool(raw, "attempted", index)
        behavior_observed = cls._optional_bool(
            raw, "behavior_observed", index
        )
        successful_behavior = cls._optional_bool(
            raw, "successful_behavior", index
        )
        cross_context_transfer_observed = cls._optional_bool(
            raw, "cross_context_transfer_observed", index
        )
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)

        if not all(
            (
                signal_id,
                signal_kind,
                source_ref,
                source_horizon,
                observed_at,
            )
        ):
            raise ValueError(
                ERROR
                + f": signal {index} identity/provenance fields are required"
            )
        if signal_kind not in VALID_SIGNAL_KINDS:
            raise ValueError(
                ERROR + f": signal {index} signal_kind is unsupported"
            )
        if support_source not in VALID_SUPPORT_SOURCES:
            raise ValueError(
                ERROR + f": signal {index} support_source is unsupported"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(
                ERROR + f": signal {index} source_tier is unsupported"
            )
        if not isinstance(historical, bool):
            raise ValueError(
                ERROR + f": signal {index} historical must be boolean"
            )
        if not isinstance(contradictory, bool):
            raise ValueError(
                ERROR + f": signal {index} contradictory must be boolean"
            )

        return {
            "signal_id": signal_id,
            "signal_kind": signal_kind,
            "skill_state": skill_state,
            "attempted": attempted,
            "behavior_observed": behavior_observed,
            "successful_behavior": successful_behavior,
            "cross_context_transfer_observed": (
                cross_context_transfer_observed
            ),
            "support_source": support_source,
            "context_label": (
                cls._clean(raw.get("context_label"), 1200) or None
            ),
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
    def _normalize_signals(
        cls,
        value: Any,
    ) -> list[dict[str, Any]]:
        if value is None:
            value = []
        if not isinstance(value, list):
            raise ValueError(ERROR + ": signals must be a list")

        by_id: dict[str, dict[str, Any]] = {}
        for index, raw in enumerate(value, start=1):
            item = cls._normalize_signal(raw, index)
            prior = by_id.get(item["signal_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(
                        ERROR + ": conflicting duplicate signal_id"
                    )
                continue
            by_id[item["signal_id"]] = item

        return sorted(
            by_id.values(),
            key=lambda item: (
                item["observed_at"],
                item["signal_kind"],
                item["signal_id"],
            ),
        )

    @classmethod
    def _decision(
        cls,
        signals: list[dict[str, Any]],
    ) -> dict[str, Any]:
        live = [item for item in signals if not item["historical"]]
        historical = [item for item in signals if item["historical"]]
        live_explicit = [
            item for item in live if item["skill_state"] is not None
        ]
        historical_explicit = [
            item
            for item in historical
            if item["skill_state"] is not None
        ]
        unresolved = [
            item for item in signals if item["skill_state"] is None
        ]
        contradictory = [
            item for item in live if item["contradictory"]
        ]

        latest_live_at = (
            max(item["observed_at"] for item in live_explicit)
            if live_explicit
            else None
        )
        latest_live = (
            [
                item
                for item in live_explicit
                if item["observed_at"] == latest_live_at
            ]
            if latest_live_at
            else []
        )
        latest_live_states = sorted(
            {item["skill_state"] for item in latest_live}
        )
        same_horizon_conflict = len(latest_live_states) > 1

        latest_historical_at = (
            max(item["observed_at"] for item in historical_explicit)
            if historical_explicit
            else None
        )
        latest_historical = (
            [
                item
                for item in historical_explicit
                if item["observed_at"] == latest_historical_at
            ]
            if latest_historical_at
            else []
        )
        latest_historical_states = sorted(
            {item["skill_state"] for item in latest_historical}
        )

        if not signals:
            result_state = "UNKNOWN_NO_GROWTH_SKILL_DATA"
            status = "UNKNOWN_NO_DATA"
            current_skill_state = "UNKNOWN"
        elif not live:
            result_state = "HISTORICAL_GROWTH_SKILL_RECEIPT_ONLY"
            status = "HISTORICAL_ONLY"
            current_skill_state = "UNKNOWN"
        elif contradictory or same_horizon_conflict:
            result_state = "CONTRADICTORY_GROWTH_SKILL_STATE"
            status = "CONTRADICTION_PRESERVED"
            current_skill_state = "UNKNOWN"
        elif latest_live_states:
            result_state = "THOR_GROWTH_SKILL_STATE_OBSERVED"
            status = "OBSERVED"
            current_skill_state = latest_live_states[0]
        else:
            result_state = "UNKNOWN_GROWTH_SKILL_STATE"
            status = "UNKNOWN_PARTIAL_DATA"
            current_skill_state = "UNKNOWN"

        return {
            "result_state": result_state,
            "status": status,
            "current_skill_state": current_skill_state,
            "live_signals": live,
            "historical_signals": historical,
            "unresolved_signals": unresolved,
            "contradictory_signals": contradictory,
            "explicit_state_signals": [
                item
                for item in signals
                if item["skill_state"] is not None
            ],
            "latest_live_observed_at": latest_live_at,
            "latest_live_states": latest_live_states,
            "latest_historical_observed_at": latest_historical_at,
            "latest_historical_states": latest_historical_states,
            "same_horizon_conflict": same_horizon_conflict,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-168",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": ["RC7", "C09"],
            "work_type": "STATE MODEL",
            "owner": "Thor Engine/Skill Model",
            "foundation_transactions": [12],
            "authority": "THOR_SIDE_ONLY",
            "source_input_types": [
                "BEHAVIOR_EPISODE",
                "SELF_REPORT",
                "SKILL_OBSERVATION",
            ],
            "skill_state_order": SKILL_STATE_ORDER,
            "state_promotion_owned_here": False,
            "stage_promotion_owner": (
                "CAP-169 Skill automaticity progression / Growth Learning"
            ),
            "repeated_success_auto_promotes": False,
            "cross_context_transfer_auto_promotes": False,
            "engine_assistance_auto_proves_automaticity": False,
            "displayed_equals_internalized": False,
            "historical_vulnerability_auto_becomes_active": False,
            "numeric_skill_score_invented": False,
            "contradictions_preserved": True,
            "thor_state_equals_ellie_state": False,
            "skill_state_implies_counterpart_desire": False,
            "skill_state_implies_relationship_movement": False,
            "skill_state_implies_selection": False,
            "skill_state_implies_enactment": False,
            "skill_state_implies_consent": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_ellie_state": False,
            "evaluation_mutates_relationship_wall": False,
            "evaluation_mutates_gates": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "cap_163_activation_alarm_implemented_here": False,
            "cap_164_regulation_state_implemented_here": False,
            "cap_165_suppression_regulation_implemented_here": False,
            "cap_166_recovery_state_implemented_here": False,
            "cap_167_ordinary_life_functioning_implemented_here": False,
            "cap_169_skill_automaticity_implemented_here": False,
            "cap_170_growth_candidate_generation_implemented_here": False,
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
        item["signals"] = json.loads(item.pop("signals_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Thor Engine/Skill Model"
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
        skill_id: str,
        skill_name: str,
        state_horizon: str,
        signals: list[dict[str, Any]],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        skill_id = self._clean(skill_id, 300)
        skill_name = self._clean(skill_name, 600)
        state_horizon = self._clean(state_horizon, 120)
        if not all((relation_id, skill_id, skill_name, state_horizon)):
            raise ValueError(
                ERROR
                + ": relation_id, skill_id, skill_name, and state_horizon "
                + "are required"
            )
        self.store.get_relation(relation_id)

        normalized = self._normalize_signals(signals)
        decision = self._decision(normalized)
        metadata = self._metadata()
        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "current_skill_state": decision["current_skill_state"],
            "skill_state_order": SKILL_STATE_ORDER,
            "latest_live_observed_at": decision[
                "latest_live_observed_at"
            ],
            "latest_live_states": decision["latest_live_states"],
            "latest_historical_observed_at": decision[
                "latest_historical_observed_at"
            ],
            "latest_historical_states": decision[
                "latest_historical_states"
            ],
            "same_horizon_conflict": decision[
                "same_horizon_conflict"
            ],
            "behavior_episodes": [
                {
                    "signal_id": item["signal_id"],
                    "signal_kind": item["signal_kind"],
                    "skill_state": item["skill_state"],
                    "attempted": item["attempted"],
                    "behavior_observed": item["behavior_observed"],
                    "successful_behavior": item[
                        "successful_behavior"
                    ],
                    "cross_context_transfer_observed": item[
                        "cross_context_transfer_observed"
                    ],
                    "support_source": item["support_source"],
                    "context_label": item["context_label"],
                    "behavior_description": item[
                        "behavior_description"
                    ],
                }
                for item in normalized
            ],
            "stage_promotion_performed": False,
            "automaticity_progression_adjudicated": False,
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
            "state_horizon": state_horizon,
            "signals": normalized,
            "source_contract": {
                "growth_skill_state_owned_by_thor_engine": True,
                "skill_state_order": SKILL_STATE_ORDER,
                "behavior_episode_input_supported": True,
                "skill_history_persisted": True,
                "latest_source_observed_live_state_resolves_current": True,
                "normal_time_ordered_state_change_is_not_contradiction": True,
                "same_horizon_conflict_is_contradiction": True,
                "repeated_success_does_not_auto_promote": True,
                "cross_context_transfer_does_not_auto_promote": True,
                "cap_169_owns_stage_promotion": True,
                "engine_assistance_is_not_spontaneous_automaticity": True,
                "displayed_is_not_internalized": True,
                "missing_source_remains_unknown": True,
                "contradictions_preserved": True,
                "thor_state_is_not_ellie_state": True,
                "skill_state_cannot_move_ellie_wall": True,
                "skill_state_cannot_redefine_gates_or_consent": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM thor_growth_skill_evaluations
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

        evaluation_id = "thor-growth-skill-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO thor_growth_skill_evaluations(
                    evaluation_id,relation_id,skill_id,skill_name,
                    state_horizon,result_state,status,current_skill_state,
                    live_signal_count,historical_signal_count,
                    unresolved_signal_count,contradictory_signal_count,
                    explicit_state_signal_count,signals_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    skill_id,
                    skill_name,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    decision["current_skill_state"],
                    len(decision["live_signals"]),
                    len(decision["historical_signals"]),
                    len(decision["unresolved_signals"]),
                    len(decision["contradictory_signals"]),
                    len(decision["explicit_state_signals"]),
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
                SELECT * FROM thor_growth_skill_evaluations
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
                SELECT * FROM thor_growth_skill_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        decision = self._decision(item["signals"])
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
        if manifest.get("relation_id") != item["relation_id"]:
            errors.append("relation_id_mismatch")
        if manifest.get("skill_id") != item["skill_id"]:
            errors.append("skill_id_mismatch")
        if manifest.get("skill_name") != item["skill_name"]:
            errors.append("skill_name_mismatch")
        if manifest.get("signals") != item["signals"]:
            errors.append("signals_payload_mismatch")
        if manifest.get("state_horizon") != item["state_horizon"]:
            errors.append("state_horizon_mismatch")
        if item["result"].get("result_state") != item["result_state"]:
            errors.append("result_payload_state_mismatch")
        if item["result"].get("status") != item["status"]:
            errors.append("result_payload_status_mismatch")
        if (
            item["result"].get("current_skill_state")
            != item["current_skill_state"]
        ):
            errors.append("result_payload_skill_state_mismatch")
        if item["result_state"] != decision["result_state"]:
            errors.append("result_state_mismatch")
        if item["status"] != decision["status"]:
            errors.append("status_mismatch")
        if item["current_skill_state"] != decision[
            "current_skill_state"
        ]:
            errors.append("current_skill_state_mismatch")
        if item["result"].get("latest_live_states") != decision[
            "latest_live_states"
        ]:
            errors.append("latest_live_states_mismatch")
        if item["result"].get("same_horizon_conflict") != decision[
            "same_horizon_conflict"
        ]:
            errors.append("same_horizon_conflict_mismatch")

        count_checks = {
            "live_signal_count": len(decision["live_signals"]),
            "historical_signal_count": len(
                decision["historical_signals"]
            ),
            "unresolved_signal_count": len(
                decision["unresolved_signals"]
            ),
            "contradictory_signal_count": len(
                decision["contradictory_signals"]
            ),
            "explicit_state_signal_count": len(
                decision["explicit_state_signals"]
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
                    SELECT * FROM thor_growth_skill_evaluations
                    WHERE relation_id=? AND skill_id=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, skill_id_clean, limit),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT * FROM thor_growth_skill_evaluations
                    WHERE relation_id=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, limit),
                ).fetchall()

        return [self._item(row) for row in rows]
