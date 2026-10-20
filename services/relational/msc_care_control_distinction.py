"""CAP-185 Learning Thor care-vs-control distinction.

Recovered source contract:
- Support/care is distinct from over-responsibility or controlling behavior.
- A control impulse is not the same thing as controlling behavior when the
  impulse is not enacted and autonomy remains respected.
- Healthy care can count as Thor-side regulated behavior without becoming
  counterpart or relationship evidence.

This engine preserves qualitative behavior/impulse evidence and never invents
a numeric care, control, or regulation score.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-THOR-CARE-CONTROL-DISTINCTION-1.0"
ERROR = "MSC-THOR-CARE-CONTROL-001"

VALID_SIGNAL_KINDS = {"SELF_REPORT", "BEHAVIOR"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CareControlDistinctionEngine:
    """Persist and classify Thor-side care/control evidence."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS thor_care_control_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    live_signal_count INTEGER NOT NULL,
                    historical_signal_count INTEGER NOT NULL,
                    unresolved_signal_count INTEGER NOT NULL,
                    contradictory_signal_count INTEGER NOT NULL,
                    care_signal_count INTEGER NOT NULL,
                    over_responsibility_signal_count INTEGER NOT NULL,
                    controlling_behavior_signal_count INTEGER NOT NULL,
                    regulated_control_impulse_signal_count INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_thor_care_control_relation
                    ON thor_care_control_evaluations(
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
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)

        care_or_support_observed = cls._optional_bool(
            raw, "care_or_support_observed", index
        )
        over_responsibility_observed = cls._optional_bool(
            raw, "over_responsibility_observed", index
        )
        control_impulse_present = cls._optional_bool(
            raw, "control_impulse_present", index
        )
        controlling_behavior_observed = cls._optional_bool(
            raw, "controlling_behavior_observed", index
        )
        autonomy_respected = cls._optional_bool(
            raw, "autonomy_respected", index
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
            "care_or_support_observed": care_or_support_observed,
            "over_responsibility_observed": over_responsibility_observed,
            "control_impulse_present": control_impulse_present,
            "controlling_behavior_observed": controlling_behavior_observed,
            "autonomy_respected": autonomy_respected,
            "care_description": (
                cls._clean(raw.get("care_description"), 2400) or None
            ),
            "impulse_description": (
                cls._clean(raw.get("impulse_description"), 2400) or None
            ),
            "behavior_description": (
                cls._clean(raw.get("behavior_description"), 2400) or None
            ),
            "source_quote_or_summary": (
                cls._clean(raw.get("source_quote_or_summary"), 4000) or None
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

    @staticmethod
    def _signal_class(item: dict[str, Any]) -> str:
        care = item["care_or_support_observed"] is True
        over = item["over_responsibility_observed"] is True
        impulse = item["control_impulse_present"] is True
        enacted = item["controlling_behavior_observed"] is True
        autonomy = item["autonomy_respected"] is True
        non_enactment_known = item["controlling_behavior_observed"] is False

        if care and (over or enacted):
            return "MIXED_CARE_WITH_OVERRESPONSIBILITY_OR_CONTROL"
        if enacted:
            return "CONTROLLING_BEHAVIOR_OBSERVED"
        if over:
            return "OVER_RESPONSIBILITY_OBSERVED"
        if impulse and non_enactment_known and autonomy and care:
            return "CARE_WITH_REGULATED_CONTROL_IMPULSE"
        if impulse and non_enactment_known and autonomy:
            return "CONTROL_IMPULSE_REGULATED_NOT_ENACTED"
        if (
            care
            and item["over_responsibility_observed"] is False
            and item["controlling_behavior_observed"] is False
            and autonomy
        ):
            return "CARE_SUPPORT_WITH_AUTONOMY"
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

        care_classes = {
            "CARE_SUPPORT_WITH_AUTONOMY",
            "CARE_WITH_REGULATED_CONTROL_IMPULSE",
            "MIXED_CARE_WITH_OVERRESPONSIBILITY_OR_CONTROL",
        }
        control_classes = {
            "OVER_RESPONSIBILITY_OBSERVED",
            "CONTROLLING_BEHAVIOR_OBSERVED",
            "MIXED_CARE_WITH_OVERRESPONSIBILITY_OR_CONTROL",
        }
        regulated_impulse_classes = {
            "CONTROL_IMPULSE_REGULATED_NOT_ENACTED",
            "CARE_WITH_REGULATED_CONTROL_IMPULSE",
        }

        live_care = [
            item for item in live
            if classes[item["signal_id"]] in care_classes
        ]
        live_control = [
            item for item in live
            if classes[item["signal_id"]] in control_classes
        ]
        live_regulated_impulse = [
            item for item in live
            if classes[item["signal_id"]] in regulated_impulse_classes
        ]
        unresolved = [
            item for item in signals
            if classes[item["signal_id"]] == "UNRESOLVED"
        ]
        contradictory = [
            item for item in live if item["contradictory"]
        ]

        if not signals:
            result_state = "UNKNOWN_NO_CARE_CONTROL_DATA"
            status = "UNKNOWN_NO_DATA"
        elif not live:
            result_state = "HISTORICAL_CARE_CONTROL_RECEIPT_ONLY"
            status = "HISTORICAL_ONLY"
        elif contradictory:
            result_state = "CONTRADICTORY_CARE_CONTROL_EVIDENCE"
            status = "CONTRADICTION_PRESERVED"
        elif live_control and live_care:
            result_state = "MIXED_CARE_AND_CONTROL_EVIDENCE"
            status = "MIXED_EVIDENCE"
        elif live_control:
            result_state = "OVER_RESPONSIBILITY_OR_CONTROL_OBSERVED"
            status = "CONTROL_RISK_OBSERVED"
        elif live_care:
            result_state = "CARE_SUPPORT_WITH_AUTONOMY"
            status = "CARE_OBSERVED"
        elif live_regulated_impulse:
            result_state = "CONTROL_IMPULSE_REGULATED_NOT_ENACTED"
            status = "REGULATED_IMPULSE"
        else:
            result_state = "UNRESOLVED_CARE_CONTROL_DISTINCTION"
            status = "UNKNOWN_PARTIAL_DATA"

        return {
            "result_state": result_state,
            "status": status,
            "classes": classes,
            "live_signals": live,
            "historical_signals": historical,
            "unresolved_signals": unresolved,
            "contradictory_signals": contradictory,
            "care_signals": [
                item
                for item in signals
                if classes[item["signal_id"]] in care_classes
            ],
            "over_responsibility_signals": [
                item
                for item in signals
                if classes[item["signal_id"]] in {
                    "OVER_RESPONSIBILITY_OBSERVED",
                    "MIXED_CARE_WITH_OVERRESPONSIBILITY_OR_CONTROL",
                }
            ],
            "controlling_behavior_signals": [
                item
                for item in signals
                if classes[item["signal_id"]] in {
                    "CONTROLLING_BEHAVIOR_OBSERVED",
                    "MIXED_CARE_WITH_OVERRESPONSIBILITY_OR_CONTROL",
                }
            ],
            "regulated_control_impulse_signals": [
                item
                for item in signals
                if classes[item["signal_id"]] in regulated_impulse_classes
            ],
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-185",
            "audit_unit": "LT-AUDIT-MIG-185",
            "source_status": "CURRENT",
            "source_discovery_state": "REPEATED-BEHAVIOR",
            "source_evidence": ["C09", "CO-033", "CO-035"],
            "work_type": "ENGINE",
            "owner": "Thor Engine/Regulation Model",
            "foundation_transactions": [12, 174, 175, 194],
            "reads": ["behavior", "impulse"],
            "care_is_control": False,
            "care_is_over_responsibility": False,
            "control_impulse_equals_controlling_behavior": False,
            "regulated_unenacted_control_impulse_supported": True,
            "care_requires_no_over_responsibility": True,
            "care_requires_no_controlling_behavior": True,
            "care_requires_autonomy_respected": True,
            "thor_growth_is_outcome_independent": True,
            "numeric_care_score_invented": False,
            "numeric_control_score_invented": False,
            "counterpart_hidden_state_inferred": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "selection_mutated": False,
            "enactment_mutated": False,
            "automatic_behavior_executed": False,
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
        item["owner"] = "Thor Engine/Regulation Model"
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
            "care_descriptions": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["care_description"],
                }
                for item in normalized
                if item["care_description"] is not None
            ],
            "impulse_descriptions": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["impulse_description"],
                }
                for item in normalized
                if item["impulse_description"] is not None
            ],
            "behavior_descriptions": [
                {
                    "signal_id": item["signal_id"],
                    "value": item["behavior_description"],
                }
                for item in normalized
                if item["behavior_description"] is not None
            ],
            "counterpart_hidden_state_inferred": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "selection_mutated": False,
            "enactment_mutated": False,
            "automatic_behavior_executed": False,
        }
        source_manifest = {
            "state_horizon": state_horizon,
            "signals": normalized,
            "source_contract": {
                "capability": "CAP-185",
                "support_care_distinct_from_over_responsibility": True,
                "support_care_distinct_from_controlling_behavior": True,
                "control_impulse_is_not_controlling_behavior": True,
                "regulated_unenacted_control_impulse_supported": True,
                "care_requires_autonomy_respected": True,
                "missing_or_ambiguous_source_remains_unknown": True,
                "thor_growth_is_outcome_independent": True,
                "classification_cannot_move_counterpart_state": True,
                "classification_cannot_redefine_gates_or_consent": True,
                "downstream_presentation_may_redefine": False,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM thor_care_control_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "thor-care-control-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO thor_care_control_evaluations(
                    evaluation_id,relation_id,state_horizon,
                    result_state,status,live_signal_count,
                    historical_signal_count,unresolved_signal_count,
                    contradictory_signal_count,care_signal_count,
                    over_responsibility_signal_count,
                    controlling_behavior_signal_count,
                    regulated_control_impulse_signal_count,
                    signals_json,result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    len(decision["live_signals"]),
                    len(decision["historical_signals"]),
                    len(decision["unresolved_signals"]),
                    len(decision["contradictory_signals"]),
                    len(decision["care_signals"]),
                    len(decision["over_responsibility_signals"]),
                    len(decision["controlling_behavior_signals"]),
                    len(decision["regulated_control_impulse_signals"]),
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
                SELECT * FROM thor_care_control_evaluations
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

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        if not evaluation_id:
            raise ValueError(ERROR + ": evaluation_id is required")
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM thor_care_control_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        decision = self._decision(item["signals"])
        expected_result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "signal_classes": [
                {
                    "signal_id": signal["signal_id"],
                    "classification": decision["classes"][
                        signal["signal_id"]
                    ],
                }
                for signal in item["signals"]
            ],
            "care_descriptions": [
                {
                    "signal_id": signal["signal_id"],
                    "value": signal["care_description"],
                }
                for signal in item["signals"]
                if signal["care_description"] is not None
            ],
            "impulse_descriptions": [
                {
                    "signal_id": signal["signal_id"],
                    "value": signal["impulse_description"],
                }
                for signal in item["signals"]
                if signal["impulse_description"] is not None
            ],
            "behavior_descriptions": [
                {
                    "signal_id": signal["signal_id"],
                    "value": signal["behavior_description"],
                }
                for signal in item["signals"]
                if signal["behavior_description"] is not None
            ],
            "counterpart_hidden_state_inferred": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "selection_mutated": False,
            "enactment_mutated": False,
            "automatic_behavior_executed": False,
        }
        expected_hash = self._source_hash(
            item["source_manifest"], item["result"]
        )
        expected_fingerprint = self._fingerprint(
            expected_hash, item["metadata"]
        )
        errors: list[str] = []

        if item["source_manifest"].get("state_horizon") != item["state_horizon"]:
            errors.append("SOURCE_MANIFEST_ROW_MISMATCH:state_horizon")
        if item["source_manifest"].get("signals") != item["signals"]:
            errors.append("SOURCE_MANIFEST_ROW_MISMATCH:signals")
        if expected_result != item["result"]:
            errors.append("RESULT_MISMATCH")
        count_expectations = {
            "live_signal_count": len(decision["live_signals"]),
            "historical_signal_count": len(decision["historical_signals"]),
            "unresolved_signal_count": len(decision["unresolved_signals"]),
            "contradictory_signal_count": len(decision["contradictory_signals"]),
            "care_signal_count": len(decision["care_signals"]),
            "over_responsibility_signal_count": len(
                decision["over_responsibility_signals"]
            ),
            "controlling_behavior_signal_count": len(
                decision["controlling_behavior_signals"]
            ),
            "regulated_control_impulse_signal_count": len(
                decision["regulated_control_impulse_signals"]
            ),
        }
        for key, expected in count_expectations.items():
            if item[key] != expected:
                errors.append(key.upper() + "_MISMATCH")
        if item["result_state"] != decision["result_state"]:
            errors.append("RESULT_STATE_MISMATCH")
        if item["status"] != decision["status"]:
            errors.append("STATUS_MISMATCH")
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("SOURCE_MANIFEST_HASH_MISMATCH")
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("FINGERPRINT_MISMATCH")
        if item["metadata"] != self._metadata():
            errors.append("METADATA_MISMATCH")
        if item["result"].get("counterpart_hidden_state_inferred") is not False:
            errors.append("COUNTERPART_HIDDEN_STATE_FIREWALL")
        if item["result"].get("relationship_state_mutated") is not False:
            errors.append("RELATIONSHIP_STATE_FIREWALL")
        if item["result"].get("automatic_behavior_executed") is not False:
            errors.append("AUTOMATIC_BEHAVIOR_FIREWALL")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "evaluation_id": evaluation_id,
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
        limit = max(1, min(1000, int(limit)))
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM thor_care_control_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        return [self._item(row) for row in rows]

    def latest_evaluation(
        self,
        relation_id: str,
    ) -> dict[str, Any] | None:
        items = self.list_evaluations(relation_id, limit=1)
        return items[0] if items else None
