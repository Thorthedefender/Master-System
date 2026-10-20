"""CAP-181 source-bounded language-retention credit.

Recovered contract:
- Triggered by review/use of prior target-language words.
- Reads prior words plus demonstrated performance.
- Credit is awarded only when retention is explicitly demonstrated.
- Exposure, display, plan membership, or missing observation cannot create credit.
- Latvian/German target-language scope from CAP-180 is preserved.
- CAP-250 owns the later weekly vocabulary state machine.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import uuid
from typing import Any


SCHEMA = "MSC-LANGUAGE-RETENTION-CREDIT-1.0"
ERROR = "MSC-LANGUAGE-RETENTION-CREDIT-001"
TARGET_LANGUAGES = {"LATVIAN", "GERMAN"}
VALID_RUN_CONTEXTS = {"REVIEW", "USE", "WEEKLY"}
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
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class LanguageRetentionCreditEngine:
    """Persist demonstrated target-language retention credit receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS language_retention_credit_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    credited_word_count INTEGER NOT NULL,
                    assessed_word_count INTEGER NOT NULL,
                    prior_words_json TEXT NOT NULL,
                    demonstrated_performance_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_language_retention_relation_day
                    ON language_retention_credit_evaluations(
                        relation_id,local_date,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _local_date(value: Any) -> str:
        text = str(value or "").strip()
        try:
            return datetime.date.fromisoformat(text).isoformat()
        except ValueError as exc:
            raise ValueError(
                ERROR + ": local_date must be ISO YYYY-MM-DD"
            ) from exc

    @classmethod
    def _language(cls, value: Any) -> str:
        raw = cls._clean(value, 80).lower()
        aliases = {
            "latvian": "LATVIAN",
            "lv": "LATVIAN",
            "lav": "LATVIAN",
            "german": "GERMAN",
            "de": "GERMAN",
            "deu": "GERMAN",
            "ger": "GERMAN",
            "english": "ENGLISH",
            "en": "ENGLISH",
            "eng": "ENGLISH",
        }
        return aliases.get(raw, raw.upper())

    @classmethod
    def _tier(cls, value: Any, label: str) -> str:
        tier = cls._clean(value, 30).lower()
        if tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + f": {label} source_tier is unsupported")
        return tier

    @classmethod
    def _prior_word(cls, raw: Any, index: int) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                ERROR + f": prior_words[{index}] must be an object"
            )
        word_id = cls._clean(raw.get("word_id"), 300)
        language = cls._language(raw.get("language"))
        word = cls._clean(raw.get("word"), 500)
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._tier(
            raw.get("source_tier"),
            f"prior_words[{index}]",
        )
        introduced_on = cls._local_date(raw.get("introduced_on"))
        if not word_id or not language or not word or not source_ref:
            raise ValueError(
                ERROR
                + f": prior_words[{index}] identity/language/word/source required"
            )
        return {
            "word_id": word_id,
            "language": language,
            "word": word,
            "gloss": cls._clean(raw.get("gloss"), 1200) or None,
            "introduced_on": introduced_on,
            "word_of_day_evaluation_id": (
                cls._clean(raw.get("word_of_day_evaluation_id"), 300)
                or None
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
        }

    @classmethod
    def _performance(cls, raw: Any, index: int) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                ERROR + f": demonstrated_performance[{index}] must be an object"
            )
        performance_id = cls._clean(raw.get("performance_id"), 300)
        word_id = cls._clean(raw.get("word_id"), 300)
        language = cls._language(raw.get("language"))
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._tier(
            raw.get("source_tier"),
            f"demonstrated_performance[{index}]",
        )
        basis = cls._clean(raw.get("demonstration_basis"), 3000)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        retained = raw.get("retention_demonstrated")
        if retained not in {True, False, None}:
            raise ValueError(
                ERROR
                + f": demonstrated_performance[{index}] retention_demonstrated "
                "must be true, false, or null"
            )
        if (
            not performance_id
            or not word_id
            or not language
            or not source_ref
            or not basis
            or not observed_at
        ):
            raise ValueError(
                ERROR
                + f": demonstrated_performance[{index}] required fields missing"
            )
        return {
            "performance_id": performance_id,
            "word_id": word_id,
            "language": language,
            "retention_demonstrated": retained,
            "demonstration_basis": basis,
            "observed_at": observed_at,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "word_of_day_evaluation_id": (
                cls._clean(raw.get("word_of_day_evaluation_id"), 300)
                or None
            ),
        }

    @classmethod
    def _normalize_source_list(
        cls,
        raw: Any,
        *,
        field: str,
        item_fn: Any,
    ) -> dict[str, Any]:
        if raw is None:
            return {
                "source_available": False,
                "items": [],
                "source_ref": None,
                "source_tier": None,
                "source_horizon": None,
            }
        if not isinstance(raw, dict):
            raise ValueError(ERROR + f": {field} must be an object")
        available = raw.get("source_available")
        if not isinstance(available, bool):
            raise ValueError(
                ERROR + f": {field} source_available must be boolean"
            )
        if not available:
            return {
                "source_available": False,
                "items": [],
                "source_ref": cls._clean(raw.get("source_ref"), 2000) or None,
                "source_tier": None,
                "source_horizon": (
                    cls._clean(raw.get("source_horizon"), 300) or None
                ),
            }

        items_raw = raw.get("items")
        if not isinstance(items_raw, list):
            raise ValueError(ERROR + f": {field}.items must be a list")
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._tier(raw.get("source_tier"), field)
        source_horizon = cls._clean(raw.get("source_horizon"), 300)
        if not source_ref or not source_horizon:
            raise ValueError(
                ERROR + f": {field} source_ref/source_horizon required"
            )
        items = [
            item_fn(item, index)
            for index, item in enumerate(items_raw)
        ]
        return {
            "source_available": True,
            "items": items,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-181",
            "audit_unit": "LT-AUDIT-MIG-181",
            "source_status": "CURRENT",
            "source_discovery_state": "REPEATED-BEHAVIOR",
            "source_evidence": ["C02", "REP-028"],
            "work_type": "LEARNING LOOP",
            "owner": "Growth Learning/Language Micro-Habit",
            "foundation_transactions": [12, 190],
            "reads": ["prior words", "demonstrated performance"],
            "credit_requires_demonstrated_performance": True,
            "exposure_alone_awards_credit": False,
            "display_alone_awards_credit": False,
            "plan_membership_alone_awards_credit": False,
            "missing_observation_awards_credit": False,
            "numeric_retention_score_invented": False,
            "target_languages": ["LATVIAN", "GERMAN"],
            "english_vocabulary_credit_allowed": False,
            "word_of_day_owner": "CAP-180 / transaction 190",
            "weekly_state_machine_owner": "CAP-250 / transaction 198",
            "weekly_state_machine_applied_here": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "automatic_behavior_executed": False,
        }

    @classmethod
    def _assess(
        cls,
        prior_words: dict[str, Any],
        performance: dict[str, Any],
    ) -> dict[str, Any]:
        if not prior_words["source_available"]:
            return {
                "result_state": "UNKNOWN_NO_PRIOR_LANGUAGE_WORD_SOURCE",
                "status": "UNKNOWN_NO_DATA",
                "credited_word_count": 0,
                "assessed_word_count": 0,
                "word_results": [],
            }

        words = prior_words["items"]
        if any(item["language"] not in TARGET_LANGUAGES for item in words):
            return {
                "result_state": "LANGUAGE_RETENTION_MISSCOPED_WORD_SET",
                "status": "MISSCOPED",
                "credited_word_count": 0,
                "assessed_word_count": 0,
                "word_results": [],
            }

        if not words:
            return {
                "result_state": "LANGUAGE_RETENTION_NO_PRIOR_WORDS",
                "status": "NO_OP",
                "credited_word_count": 0,
                "assessed_word_count": 0,
                "word_results": [],
            }

        word_ids = [item["word_id"] for item in words]
        if len(word_ids) != len(set(word_ids)):
            raise ValueError(ERROR + ": prior word_id values must be unique")

        if not performance["source_available"]:
            return {
                "result_state": "UNKNOWN_NO_DEMONSTRATED_PERFORMANCE",
                "status": "UNKNOWN_NO_DATA",
                "credited_word_count": 0,
                "assessed_word_count": len(words),
                "word_results": [
                    {
                        "word_id": word["word_id"],
                        "language": word["language"],
                        "word": word["word"],
                        "credit_state": "UNSAMPLED",
                        "credited": False,
                        "performance_ids": [],
                    }
                    for word in words
                ],
            }

        if any(
            item["language"] not in TARGET_LANGUAGES
            for item in performance["items"]
        ):
            return {
                "result_state": "LANGUAGE_RETENTION_MISSCOPED_PERFORMANCE",
                "status": "MISSCOPED",
                "credited_word_count": 0,
                "assessed_word_count": len(words),
                "word_results": [],
            }

        performance_ids = [
            item["performance_id"] for item in performance["items"]
        ]
        if len(performance_ids) != len(set(performance_ids)):
            raise ValueError(
                ERROR + ": performance_id values must be unique"
            )

        word_languages = {
            item["word_id"]: item["language"] for item in words
        }
        identity_conflicts = [
            item
            for item in performance["items"]
            if (
                item["word_id"] in word_languages
                and item["language"] != word_languages[item["word_id"]]
            )
        ]
        if identity_conflicts:
            return {
                "result_state":
                    "LANGUAGE_RETENTION_IDENTITY_CONTRADICTION",
                "status": "CONTRADICTION_PRESERVED",
                "credited_word_count": 0,
                "assessed_word_count": len(words),
                "word_results": [],
            }

        by_word: dict[str, list[dict[str, Any]]] = {
            word_id: [] for word_id in word_ids
        }
        for item in performance["items"]:
            if item["word_id"] not in by_word:
                continue
            by_word[item["word_id"]].append(item)

        results: list[dict[str, Any]] = []
        credited_count = 0
        for word in words:
            samples = by_word[word["word_id"]]
            states = [
                sample["retention_demonstrated"] for sample in samples
            ]
            true_count = sum(state is True for state in states)
            false_count = sum(state is False for state in states)
            unknown_count = sum(state is None for state in states)

            if not samples:
                credit_state = "UNSAMPLED"
                credited = False
            elif true_count and not false_count and not unknown_count:
                credit_state = "CREDITED"
                credited = True
            elif false_count and not true_count and not unknown_count:
                credit_state = "NOT_DEMONSTRATED"
                credited = False
            elif true_count and (false_count or unknown_count):
                credit_state = "MIXED_OR_UNRESOLVED"
                credited = False
            elif false_count and unknown_count:
                credit_state = "MIXED_OR_UNRESOLVED"
                credited = False
            else:
                credit_state = "UNRESOLVED"
                credited = False

            if credited:
                credited_count += 1
            results.append(
                {
                    "word_id": word["word_id"],
                    "language": word["language"],
                    "word": word["word"],
                    "credit_state": credit_state,
                    "credited": credited,
                    "performance_ids": [
                        sample["performance_id"] for sample in samples
                    ],
                    "demonstrated_true_count": true_count,
                    "demonstrated_false_count": false_count,
                    "unresolved_count": unknown_count,
                }
            )

        sampled = [
            item for item in results if item["credit_state"] != "UNSAMPLED"
        ]
        if not sampled:
            result_state = "UNKNOWN_NO_MATCHED_DEMONSTRATED_PERFORMANCE"
            status = "UNKNOWN_NO_DATA"
        elif credited_count == len(words):
            result_state = "LANGUAGE_RETENTION_CREDIT_CONFIRMED"
            status = "CREDITED"
        elif credited_count > 0:
            result_state = "LANGUAGE_RETENTION_PARTIAL_CREDIT"
            status = "PARTIAL"
        elif all(
            item["credit_state"] == "NOT_DEMONSTRATED"
            for item in sampled
        ) and len(sampled) == len(words):
            result_state = "LANGUAGE_RETENTION_NOT_DEMONSTRATED"
            status = "NO_CREDIT"
        else:
            result_state = "LANGUAGE_RETENTION_UNRESOLVED"
            status = "PARTIAL"

        return {
            "result_state": result_state,
            "status": status,
            "credited_word_count": credited_count,
            "assessed_word_count": len(words),
            "word_results": results,
        }

    @classmethod
    def _result(
        cls,
        prior_words: dict[str, Any],
        performance: dict[str, Any],
    ) -> dict[str, Any]:
        assessment = cls._assess(prior_words, performance)
        return {
            **assessment,
            "credit_unit": "demonstrated_retained_word",
            "numeric_retention_score": None,
            "numeric_retention_score_invented": False,
            "credit_requires_demonstrated_performance": True,
            "exposure_alone_awards_credit": False,
            "display_alone_awards_credit": False,
            "plan_membership_alone_awards_credit": False,
            "missing_observation_awards_credit": False,
            "english_vocabulary_credit_awarded": False,
            "weekly_state_machine_applied": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "automatic_behavior_executed": False,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["prior_words"] = json.loads(item.pop("prior_words_json"))
        item["demonstrated_performance"] = json.loads(
            item.pop("demonstrated_performance_json")
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Language Micro-Habit"
        item["numeric_retention_score"] = None
        item["relationship_state_mutated"] = False
        item["counterpart_state_mutated"] = False
        item["raw_evidence_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        local_date: str,
        run_context: str,
        state_horizon: str,
        prior_words: dict[str, Any] | None,
        demonstrated_performance: dict[str, Any] | None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        local_date = self._local_date(local_date)
        run_context = self._clean(run_context, 40).upper()
        state_horizon = self._clean(state_horizon, 300)
        if not relation_id or not state_horizon:
            raise ValueError(
                ERROR + ": relation_id and state_horizon are required"
            )
        if run_context not in VALID_RUN_CONTEXTS:
            raise ValueError(ERROR + ": run_context is unsupported")
        self.store.get_relation(relation_id)

        words = self._normalize_source_list(
            prior_words,
            field="prior_words",
            item_fn=self._prior_word,
        )
        performance = self._normalize_source_list(
            demonstrated_performance,
            field="demonstrated_performance",
            item_fn=self._performance,
        )
        result = self._result(words, performance)
        metadata = self._metadata()
        source_manifest = {
            "relation_id": relation_id,
            "local_date": local_date,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "prior_words": words,
            "demonstrated_performance": performance,
            "source_contract": {
                "capability": "CAP-181",
                "trigger": "review/use",
                "prior_words_required_for_credit": True,
                "demonstrated_performance_required_for_credit": True,
                "credit_from_exposure_forbidden": True,
                "credit_from_display_forbidden": True,
                "credit_from_plan_membership_forbidden": True,
                "credit_from_missing_observation_forbidden": True,
                "latvian_german_target_scope_preserved": True,
                "word_of_day_owned_by_cap_180": True,
                "weekly_state_machine_owned_by_cap_250": True,
                "downstream_presentation_may_redefine": False,
            },
        }
        source_hash = _sha(
            {"source_manifest": source_manifest, "result": result}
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
                SELECT * FROM language_retention_credit_evaluations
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

        evaluation_id = "language-retention-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO language_retention_credit_evaluations(
                    evaluation_id,relation_id,local_date,run_context,
                    state_horizon,result_state,status,credited_word_count,
                    assessed_word_count,prior_words_json,
                    demonstrated_performance_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    local_date,
                    run_context,
                    state_horizon,
                    result["result_state"],
                    result["status"],
                    result["credited_word_count"],
                    result["assessed_word_count"],
                    _json(words),
                    _json(performance),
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
                SELECT * FROM language_retention_credit_evaluations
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
                SELECT * FROM language_retention_credit_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        expected = self._result(
            item["prior_words"],
            item["demonstrated_performance"],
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
        for key in (
            "relation_id",
            "local_date",
            "run_context",
            "state_horizon",
        ):
            if manifest.get(key) != item[key]:
                errors.append(key + "_mismatch")
        if manifest.get("prior_words") != item["prior_words"]:
            errors.append("prior_words_payload_mismatch")
        if (
            manifest.get("demonstrated_performance")
            != item["demonstrated_performance"]
        ):
            errors.append("demonstrated_performance_payload_mismatch")
        for key in (
            "result_state",
            "status",
            "credited_word_count",
            "assessed_word_count",
        ):
            if item.get(key) != expected.get(key):
                errors.append(key + "_mismatch")
            if item["result"].get(key) != expected.get(key):
                errors.append("result_payload_" + key + "_mismatch")
        for key in (
            "numeric_retention_score",
            "numeric_retention_score_invented",
            "credit_requires_demonstrated_performance",
            "exposure_alone_awards_credit",
            "display_alone_awards_credit",
            "plan_membership_alone_awards_credit",
            "missing_observation_awards_credit",
            "english_vocabulary_credit_awarded",
            "weekly_state_machine_applied",
            "relationship_state_mutated",
            "counterpart_state_mutated",
            "raw_evidence_mutated",
            "calibration_mutated",
            "gates_mutated",
            "consent_mutated",
            "automatic_behavior_executed",
        ):
            if item["result"].get(key) != expected[key]:
                errors.append("result_payload_" + key + "_mismatch")
        if item["result"].get("word_results") != expected["word_results"]:
            errors.append("result_payload_word_results_mismatch")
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
        local_date: str | None = None,
    ) -> dict[str, Any] | None:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        date_value = self._local_date(local_date) if local_date else None
        with self.store.connect() as con:
            if date_value:
                row = con.execute(
                    """
                    SELECT * FROM language_retention_credit_evaluations
                    WHERE relation_id=? AND local_date=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT 1
                    """,
                    (relation_id, date_value),
                ).fetchone()
            else:
                row = con.execute(
                    """
                    SELECT * FROM language_retention_credit_evaluations
                    WHERE relation_id=?
                    ORDER BY local_date DESC,created_at DESC,evaluation_id DESC
                    LIMIT 1
                    """,
                    (relation_id,),
                ).fetchone()
        return self._item(row) if row is not None else None

    def list_evaluations(
        self,
        relation_id: str,
        *,
        local_date: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit_value = max(1, min(500, int(limit)))
        date_value = self._local_date(local_date) if local_date else None
        with self.store.connect() as con:
            if date_value:
                rows = con.execute(
                    """
                    SELECT * FROM language_retention_credit_evaluations
                    WHERE relation_id=? AND local_date=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, date_value, limit_value),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT * FROM language_retention_credit_evaluations
                    WHERE relation_id=?
                    ORDER BY local_date DESC,created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, limit_value),
                ).fetchall()
        return [self._item(row) for row in rows]
