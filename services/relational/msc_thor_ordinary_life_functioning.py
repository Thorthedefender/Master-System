"""CAP-167 Learning Thor ordinary-life functioning state.

Ordinary-life functioning is Thor-side daily behavior across work, home,
parenting, money, health, family, and schedule domains. Source behavior can
strengthen functioning while relational uncertainty or emotional background
load remains present. Ordinary-life integration is outcome-independent and does
not create romance, counterpart, relationship, consent, selection, enactment,
or calibration evidence.

A completed task or explicit progress can support functioning. An unfinished
task alone is not automatic impairment; impairment requires explicit source
support. Missing or ambiguous evidence remains unknown.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-THOR-ORDINARY-LIFE-FUNCTIONING-1.0"
ERROR = "MSC-THOR-ORDINARY-LIFE-001"

VALID_SIGNAL_KINDS = {"SELF_REPORT", "BEHAVIOR", "DAILY_REPORT"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}
VALID_DOMAINS = {
    "WORK",
    "HOME",
    "PARENTING",
    "MONEY",
    "HEALTH",
    "FAMILY",
    "SCHEDULE",
    "OTHER_ORDINARY_LIFE",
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


class ThorOrdinaryLifeFunctioningEngine:
    """Persist and classify Thor-side ordinary-life functioning evidence."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS thor_ordinary_life_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    live_signal_count INTEGER NOT NULL,
                    historical_signal_count INTEGER NOT NULL,
                    unknown_signal_count INTEGER NOT NULL,
                    contradictory_signal_count INTEGER NOT NULL,
                    functioning_observed_signal_count INTEGER NOT NULL,
                    impairment_observed_signal_count INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_thor_ordinary_life_relation
                    ON thor_ordinary_life_evaluations(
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
        domain = cls._clean(raw.get("domain"), 60).upper()
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)

        functioning_observed = cls._optional_bool(
            raw, "functioning_observed", index
        )
        task_completed = cls._optional_bool(
            raw, "task_completed", index
        )
        task_progress_observed = cls._optional_bool(
            raw, "task_progress_observed", index
        )
        relational_uncertainty_present = cls._optional_bool(
            raw, "relational_uncertainty_present", index
        )
        emotional_background_load_present = cls._optional_bool(
            raw, "emotional_background_load_present", index
        )
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)

        if not all(
            (
                signal_id,
                signal_kind,
                domain,
                source_ref,
                source_horizon,
                observed_at,
            )
        ):
            raise ValueError(
                ERROR
                + f": signal {index} identity/domain/provenance fields are required"
            )
        if signal_kind not in VALID_SIGNAL_KINDS:
            raise ValueError(
                ERROR + f": signal {index} signal_kind is unsupported"
            )
        if domain not in VALID_DOMAINS:
            raise ValueError(
                ERROR + f": signal {index} domain is unsupported"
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
            "domain": domain,
            "functioning_observed": functioning_observed,
            "task_completed": task_completed,
            "task_progress_observed": task_progress_observed,
            "relational_uncertainty_present": (
                relational_uncertainty_present
            ),
            "emotional_background_load_present": (
                emotional_background_load_present
            ),
            "activity_description": (
                cls._clean(raw.get("activity_description"), 2400) or None
            ),
            "functioning_description": (
                cls._clean(raw.get("functioning_description"), 2400)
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
                item["domain"],
                item["signal_kind"],
                item["signal_id"],
            ),
        )

    @staticmethod
    def _signal_class(item: dict[str, Any]) -> str:
        if item["functioning_observed"] is True:
            return "FUNCTIONING_OBSERVED"
        if item["functioning_observed"] is False:
            return "FUNCTIONING_IMPAIRMENT_OBSERVED"
        if item["task_completed"] is True:
            return "FUNCTIONING_OBSERVED"
        if item["task_progress_observed"] is True:
            return "FUNCTIONING_OBSERVED"
        return "UNRESOLVED"

    @classmethod
    def _decision(
        cls,
        signals: list[dict[str, Any]],
    ) -> dict[str, Any]:
        live = [item for item in signals if not item["historical"]]
        historical = [item for item in signals if item["historical"]]
        classes = {
            item["signal_id"]: cls._signal_class(item)
            for item in signals
        }
        live_functioning = [
            item
            for item in live
            if classes[item["signal_id"]] == "FUNCTIONING_OBSERVED"
        ]
        live_impairment = [
            item
            for item in live
            if classes[item["signal_id"]]
            == "FUNCTIONING_IMPAIRMENT_OBSERVED"
        ]
        unknown = [
            item
            for item in signals
            if classes[item["signal_id"]] == "UNRESOLVED"
        ]
        contradictory = [
            item for item in live if item["contradictory"]
        ]
        explicit_live_conflict = bool(
            live_functioning and live_impairment
        )

        if not signals:
            result_state = "UNKNOWN_NO_THOR_ORDINARY_LIFE_DATA"
            status = "UNKNOWN_NO_DATA"
        elif not live:
            result_state = (
                "HISTORICAL_THOR_ORDINARY_LIFE_RECEIPT_ONLY"
            )
            status = "HISTORICAL_ONLY"
        elif contradictory or explicit_live_conflict:
            result_state = (
                "CONTRADICTORY_THOR_ORDINARY_LIFE_FUNCTIONING"
            )
            status = "CONTRADICTION_PRESERVED"
        elif live_functioning:
            result_state = "THOR_ORDINARY_LIFE_FUNCTIONING_OBSERVED"
            status = "OBSERVED"
        elif live_impairment and not [
            item
            for item in live
            if classes[item["signal_id"]] == "UNRESOLVED"
        ]:
            result_state = (
                "THOR_ORDINARY_LIFE_IMPAIRMENT_OBSERVED"
            )
            status = "OBSERVED"
        else:
            result_state = "UNKNOWN_THOR_ORDINARY_LIFE_FUNCTIONING"
            status = "UNKNOWN_PARTIAL_DATA"

        return {
            "result_state": result_state,
            "status": status,
            "classes": classes,
            "live_signals": live,
            "historical_signals": historical,
            "unknown_signals": unknown,
            "contradictory_signals": contradictory,
            "functioning_observed_signals": [
                item
                for item in signals
                if classes[item["signal_id"]] == "FUNCTIONING_OBSERVED"
            ],
            "impairment_observed_signals": [
                item
                for item in signals
                if classes[item["signal_id"]]
                == "FUNCTIONING_IMPAIRMENT_OBSERVED"
            ],
            "explicit_live_conflict": explicit_live_conflict,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-167",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": ["C01", "C09"],
            "work_type": "STATE MODEL",
            "owner": "Thor Engine/Function Model",
            "foundation_transactions": [12],
            "authority": "THOR_SIDE_ONLY",
            "source_input_types": [
                "SELF_REPORT",
                "BEHAVIOR",
                "DAILY_REPORT",
            ],
            "ordinary_life_domains": sorted(VALID_DOMAINS),
            "task_completion_can_support_functioning": True,
            "task_progress_can_support_functioning": True,
            "unfinished_task_alone_is_impairment": False,
            "relational_uncertainty_blocks_functioning_credit": False,
            "emotional_background_load_blocks_functioning_credit": False,
            "counterpart_response_required_for_functioning_credit": False,
            "ordinary_life_evidence_inflates_romance": False,
            "numeric_functioning_score_invented": False,
            "contradictions_preserved": True,
            "thor_state_equals_ellie_state": False,
            "functioning_implies_counterpart_desire": False,
            "functioning_implies_relationship_movement": False,
            "functioning_implies_selection": False,
            "functioning_implies_enactment": False,
            "functioning_implies_consent": False,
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
            "cap_168_growth_skill_model_implemented_here": False,
            "cap_169_skill_automaticity_implemented_here": False,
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
        item["owner"] = "Thor Engine/Function Model"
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
        state_horizon: str,
        signals: list[dict[str, Any]],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        state_horizon = self._clean(state_horizon, 120)
        if not relation_id or not state_horizon:
            raise ValueError(
                ERROR + ": relation_id and state_horizon are required"
            )
        self.store.get_relation(relation_id)

        normalized = self._normalize_signals(signals)
        decision = self._decision(normalized)
        metadata = self._metadata()
        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "signal_classes": [
                {
                    "signal_id": item["signal_id"],
                    "classification": decision["classes"][
                        item["signal_id"]
                    ],
                }
                for item in normalized
            ],
            "domain_activity": [
                {
                    "signal_id": item["signal_id"],
                    "domain": item["domain"],
                    "activity_description": item[
                        "activity_description"
                    ],
                }
                for item in normalized
                if item["activity_description"] is not None
            ],
            "functioning_descriptions": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["functioning_description"],
                }
                for item in normalized
                if item["functioning_description"] is not None
            ],
            "uncertainty_independent_functioning_signals": [
                item["signal_id"]
                for item in normalized
                if decision["classes"][item["signal_id"]]
                == "FUNCTIONING_OBSERVED"
                and item["relational_uncertainty_present"] is True
            ],
            "emotional_load_independent_functioning_signals": [
                item["signal_id"]
                for item in normalized
                if decision["classes"][item["signal_id"]]
                == "FUNCTIONING_OBSERVED"
                and item["emotional_background_load_present"] is True
            ],
            "explicit_live_conflict": decision[
                "explicit_live_conflict"
            ],
            "ellie_state_inferred": False,
            "relationship_wall_motion_performed": False,
            "gate_motion_performed": False,
            "consent_change_performed": False,
            "calibration_change_performed": False,
            "recovery_state_adjudicated": False,
            "growth_skill_state_adjudicated": False,
        }
        source_manifest = {
            "state_horizon": state_horizon,
            "signals": normalized,
            "source_contract": {
                "ordinary_life_owned_by_thor_engine": True,
                "work_home_parenting_reports_supported": True,
                "ordinary_life_domains_preserved": True,
                "task_completion_can_support_functioning": True,
                "task_progress_can_support_functioning": True,
                "unfinished_task_alone_is_not_impairment": True,
                "functioning_can_improve_under_uncertainty": True,
                "functioning_can_persist_under_emotional_load": True,
                "counterpart_response_not_required": True,
                "ordinary_life_does_not_inflate_romance": True,
                "missing_source_remains_unknown": True,
                "contradictions_preserved": True,
                "thor_state_is_not_ellie_state": True,
                "functioning_cannot_move_ellie_wall": True,
                "functioning_cannot_redefine_gates_or_consent": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM thor_ordinary_life_evaluations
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

        evaluation_id = "thor-ordinary-life-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO thor_ordinary_life_evaluations(
                    evaluation_id,relation_id,state_horizon,
                    result_state,status,live_signal_count,
                    historical_signal_count,unknown_signal_count,
                    contradictory_signal_count,
                    functioning_observed_signal_count,
                    impairment_observed_signal_count,signals_json,
                    result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    len(decision["live_signals"]),
                    len(decision["historical_signals"]),
                    len(decision["unknown_signals"]),
                    len(decision["contradictory_signals"]),
                    len(decision["functioning_observed_signals"]),
                    len(decision["impairment_observed_signals"]),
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
                SELECT * FROM thor_ordinary_life_evaluations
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
                SELECT * FROM thor_ordinary_life_evaluations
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

        if item["source_manifest"].get("signals") != item["signals"]:
            errors.append("signals_payload_mismatch")
        if (
            item["source_manifest"].get("state_horizon")
            != item["state_horizon"]
        ):
            errors.append("state_horizon_mismatch")
        if item["result"].get("result_state") != item["result_state"]:
            errors.append("result_payload_state_mismatch")
        if item["result"].get("status") != item["status"]:
            errors.append("result_payload_status_mismatch")
        if item["result_state"] != decision["result_state"]:
            errors.append("result_state_mismatch")
        if item["status"] != decision["status"]:
            errors.append("status_mismatch")

        expected_classes = [
            {
                "signal_id": signal["signal_id"],
                "classification": decision["classes"][
                    signal["signal_id"]
                ],
            }
            for signal in item["signals"]
        ]
        if item["result"].get("signal_classes") != expected_classes:
            errors.append("signal_classes_mismatch")

        count_checks = {
            "live_signal_count": len(decision["live_signals"]),
            "historical_signal_count": len(
                decision["historical_signals"]
            ),
            "unknown_signal_count": len(decision["unknown_signals"]),
            "contradictory_signal_count": len(
                decision["contradictory_signals"]
            ),
            "functioning_observed_signal_count": len(
                decision["functioning_observed_signals"]
            ),
            "impairment_observed_signal_count": len(
                decision["impairment_observed_signals"]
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
                SELECT * FROM thor_ordinary_life_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()

        return [self._item(row) for row in rows]
