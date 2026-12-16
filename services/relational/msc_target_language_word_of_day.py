"""CAP-180 target-language Word-of-Day.

Recovered source correction:
- Word-of-Day is a target-language micro-habit.
- Latvian is primary, German is secondary.
- English vocabulary is out of scope.
- Selection reads the language plan and prior review state.
- This capability does not award retention credit (CAP-181) and does not own
  the later vocabulary weekly-state machine (CAP-250).
"""
from __future__ import annotations

import datetime
import hashlib
import json
import uuid
from typing import Any


SCHEMA = "MSC-TARGET-LANGUAGE-WORD-OF-DAY-1.0"
ERROR = "MSC-TARGET-LANGUAGE-WORD-OF-DAY-001"
VALID_RUN_CONTEXTS = {"MORNING", "REVIEW"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3", "derived"}
TARGET_ORDER = ("LATVIAN", "GERMAN")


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


class TargetLanguageWordOfDayEngine:
    """Persist source-bounded Latvian/German Word-of-Day receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS target_language_word_of_day_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    selected_language TEXT,
                    selected_word TEXT,
                    selected_candidate_id TEXT,
                    selection_source TEXT,
                    language_plan_json TEXT NOT NULL,
                    prior_review_state_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_target_word_relation_day
                    ON target_language_word_of_day_evaluations(
                        relation_id,local_date,created_at DESC
                    );
                CREATE INDEX IF NOT EXISTS idx_target_word_language
                    ON target_language_word_of_day_evaluations(
                        relation_id,selected_language,created_at DESC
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
    def _source_tier(cls, value: Any, label: str) -> str:
        tier = cls._clean(value, 30).lower()
        if tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + f": {label} source_tier is unsupported")
        return tier

    @classmethod
    def _candidate(
        cls,
        raw: Any,
        *,
        ordinal: int,
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                ERROR + f": candidates[{ordinal - 1}] must be an object"
            )
        candidate_id = cls._clean(raw.get("candidate_id"), 300)
        language = cls._language(raw.get("language"))
        word = cls._clean(raw.get("word"), 500)
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._source_tier(
            raw.get("source_tier"),
            f"candidates[{ordinal - 1}]",
        )
        if not candidate_id or not language or not word or not source_ref:
            raise ValueError(
                ERROR
                + f": candidates[{ordinal - 1}] identity/language/word/source required"
            )
        supplied_ordinal = raw.get("ordinal", ordinal)
        if (
            isinstance(supplied_ordinal, bool)
            or not isinstance(supplied_ordinal, int)
            or supplied_ordinal < 1
        ):
            raise ValueError(
                ERROR + f": candidates[{ordinal - 1}] ordinal must be positive"
            )
        return {
            "candidate_id": candidate_id,
            "language": language,
            "word": word,
            "gloss": cls._clean(raw.get("gloss"), 1200) or None,
            "pronunciation": (
                cls._clean(raw.get("pronunciation"), 1200) or None
            ),
            "example": cls._clean(raw.get("example"), 3000) or None,
            "notes": cls._clean(raw.get("notes"), 3000) or None,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "ordinal": int(supplied_ordinal),
        }

    @classmethod
    def _normalize_plan(cls, raw: Any) -> dict[str, Any]:
        if raw is None:
            raw = {"source_available": False}
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": language_plan must be an object")
        source_available = raw.get("source_available")
        if not isinstance(source_available, bool):
            raise ValueError(
                ERROR + ": language_plan source_available must be boolean"
            )
        if not source_available:
            return {
                "source_available": False,
                "primary_language": None,
                "secondary_language": None,
                "candidates": [],
                "source_ref": (
                    cls._clean(raw.get("source_ref"), 2000) or None
                ),
                "source_tier": None,
                "source_horizon": (
                    cls._clean(raw.get("source_horizon"), 300) or None
                ),
            }

        primary = cls._language(raw.get("primary_language"))
        secondary = cls._language(raw.get("secondary_language"))
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._source_tier(
            raw.get("source_tier"),
            "language_plan",
        )
        source_horizon = cls._clean(raw.get("source_horizon"), 300)
        candidates_raw = raw.get("candidates")
        if not source_ref or not source_horizon:
            raise ValueError(
                ERROR + ": language_plan source_ref/source_horizon required"
            )
        if not isinstance(candidates_raw, list):
            raise ValueError(ERROR + ": language_plan candidates must be a list")
        candidates = [
            cls._candidate(item, ordinal=index)
            for index, item in enumerate(candidates_raw, start=1)
        ]
        ids = [item["candidate_id"] for item in candidates]
        if len(ids) != len(set(ids)):
            raise ValueError(ERROR + ": candidate_id values must be unique")
        return {
            "source_available": True,
            "primary_language": primary,
            "secondary_language": secondary,
            "candidates": candidates,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
        }

    @classmethod
    def _review_word(cls, raw: Any) -> dict[str, Any] | None:
        if raw is None:
            return None
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": prior review active_word must be an object")
        candidate_id = cls._clean(raw.get("candidate_id"), 300)
        language = cls._language(raw.get("language"))
        word = cls._clean(raw.get("word"), 500)
        if not candidate_id or not language or not word:
            raise ValueError(
                ERROR + ": prior review active_word identity/language/word required"
            )
        return {
            "candidate_id": candidate_id,
            "language": language,
            "word": word,
            "gloss": cls._clean(raw.get("gloss"), 1200) or None,
            "pronunciation": (
                cls._clean(raw.get("pronunciation"), 1200) or None
            ),
            "example": cls._clean(raw.get("example"), 3000) or None,
            "notes": cls._clean(raw.get("notes"), 3000) or None,
            "source_ref": (
                cls._clean(raw.get("source_ref"), 2000) or None
            ),
            "source_tier": (
                cls._source_tier(
                    raw.get("source_tier"),
                    "prior_review_state.active_word",
                )
                if raw.get("source_tier") is not None
                else None
            ),
        }

    @classmethod
    def _normalize_review(cls, raw: Any) -> dict[str, Any]:
        if raw is None:
            raw = {"source_available": False}
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": prior_review_state must be an object")
        source_available = raw.get("source_available")
        if not isinstance(source_available, bool):
            raise ValueError(
                ERROR + ": prior_review_state source_available must be boolean"
            )
        if not source_available:
            return {
                "source_available": False,
                "local_date": None,
                "active_word": None,
                "source_ref": (
                    cls._clean(raw.get("source_ref"), 2000) or None
                ),
                "source_tier": None,
                "source_horizon": (
                    cls._clean(raw.get("source_horizon"), 300) or None
                ),
            }

        review_date = cls._local_date(raw.get("local_date"))
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._source_tier(
            raw.get("source_tier"),
            "prior_review_state",
        )
        source_horizon = cls._clean(raw.get("source_horizon"), 300)
        if not source_ref or not source_horizon:
            raise ValueError(
                ERROR
                + ": prior_review_state source_ref/source_horizon required"
            )
        return {
            "source_available": True,
            "local_date": review_date,
            "active_word": cls._review_word(raw.get("active_word")),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-180",
            "audit_unit": "LT-AUDIT-MIG-180",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT-CORRECTION",
            "source_evidence": ["C02 correction", "CO-043", "REP-028"],
            "source_error_code": "GE2-WORD-LEARNING-016",
            "work_type": "UI/LEARNING LOOP",
            "owner": "Growth Learning/Language Micro-Habit",
            "foundation_transactions": [12],
            "target_languages": ["LATVIAN", "GERMAN"],
            "primary_language": "LATVIAN",
            "secondary_language": "GERMAN",
            "english_vocabulary_is_target": False,
            "word_text_may_be_invented": False,
            "gloss_may_be_invented": False,
            "pronunciation_may_be_invented": False,
            "retention_credit_owner": "CAP-181 / transaction 191",
            "retention_credit_awarded_here": False,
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
    def _decision(
        cls,
        local_date: str,
        plan: dict[str, Any],
        review: dict[str, Any],
    ) -> dict[str, Any]:
        if not plan["source_available"]:
            return {
                "result_state": "UNKNOWN_NO_TARGET_LANGUAGE_PLAN",
                "status": "UNKNOWN_NO_DATA",
                "selection_source": None,
                "selected": None,
            }

        if (
            plan["primary_language"] != "LATVIAN"
            or plan["secondary_language"] != "GERMAN"
        ):
            return {
                "result_state": "TARGET_LANGUAGE_PLAN_MISSCOPED",
                "status": "MISSCOPED",
                "selection_source": None,
                "selected": None,
            }

        if (
            review["source_available"]
            and review["local_date"] == local_date
            and review["active_word"] is not None
        ):
            active = review["active_word"]
            if active["language"] not in TARGET_ORDER:
                return {
                    "result_state": "PRIOR_REVIEW_WORD_MISSCOPED",
                    "status": "MISSCOPED",
                    "selection_source": "PRIOR_REVIEW_STATE",
                    "selected": None,
                }
            return {
                "result_state": "TARGET_LANGUAGE_WORD_OF_DAY_HELD",
                "status": "ACTIVE",
                "selection_source": "PRIOR_REVIEW_STATE",
                "selected": active,
            }

        target_candidates = [
            item
            for item in plan["candidates"]
            if item["language"] in TARGET_ORDER
        ]
        if not target_candidates:
            if any(
                item["language"] == "ENGLISH"
                for item in plan["candidates"]
            ):
                return {
                    "result_state": "WORD_OF_DAY_MISSCOPED_ENGLISH_ONLY",
                    "status": "MISSCOPED",
                    "selection_source": None,
                    "selected": None,
                }
            return {
                "result_state": "UNKNOWN_NO_TARGET_LANGUAGE_WORD_CANDIDATE",
                "status": "UNKNOWN_NO_DATA",
                "selection_source": None,
                "selected": None,
            }

        rank = {language: index for index, language in enumerate(TARGET_ORDER)}
        selected = sorted(
            target_candidates,
            key=lambda item: (
                rank[item["language"]],
                item["ordinal"],
                item["candidate_id"],
            ),
        )[0]
        return {
            "result_state": "TARGET_LANGUAGE_WORD_OF_DAY_SELECTED",
            "status": "ACTIVE",
            "selection_source": "LANGUAGE_PLAN",
            "selected": selected,
        }

    @classmethod
    def _result(
        cls,
        local_date: str,
        plan: dict[str, Any],
        review: dict[str, Any],
    ) -> dict[str, Any]:
        decision = cls._decision(local_date, plan, review)
        selected = decision["selected"]
        return {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "selection_source": decision["selection_source"],
            "local_date": local_date,
            "target_language_order": list(TARGET_ORDER),
            "primary_language": "LATVIAN",
            "secondary_language": "GERMAN",
            "selected_language": (
                selected["language"] if selected is not None else None
            ),
            "selected_word": (
                selected["word"] if selected is not None else None
            ),
            "selected_candidate_id": (
                selected["candidate_id"] if selected is not None else None
            ),
            "selected_word_payload": selected,
            "english_vocabulary_selected": False,
            "source_word_invented": False,
            "source_gloss_invented": False,
            "source_pronunciation_invented": False,
            "retention_credit_awarded": False,
            "weekly_state_machine_applied": False,
            "prior_review_can_hold_same_day_word": True,
            "prior_day_review_forces_same_word": False,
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
        item["language_plan"] = json.loads(item.pop("language_plan_json"))
        item["prior_review_state"] = json.loads(
            item.pop("prior_review_state_json")
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Language Micro-Habit"
        item["english_vocabulary_selected"] = False
        item["retention_credit_awarded"] = False
        item["weekly_state_machine_applied"] = False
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
        language_plan: dict[str, Any] | None,
        prior_review_state: dict[str, Any] | None = None,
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

        plan = self._normalize_plan(language_plan)
        review = self._normalize_review(prior_review_state)
        result = self._result(local_date, plan, review)
        metadata = self._metadata()
        source_manifest = {
            "relation_id": relation_id,
            "local_date": local_date,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "language_plan": plan,
            "prior_review_state": review,
            "source_contract": {
                "capability": "CAP-180",
                "primary_language": "LATVIAN",
                "secondary_language": "GERMAN",
                "english_vocabulary_is_out_of_scope": True,
                "language_plan_is_selection_source": True,
                "same_day_prior_review_may_hold_word": True,
                "retention_credit_owned_by_cap_181": True,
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
                SELECT * FROM target_language_word_of_day_evaluations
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

        evaluation_id = "target-language-word-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO target_language_word_of_day_evaluations(
                    evaluation_id,relation_id,local_date,run_context,
                    state_horizon,result_state,status,selected_language,
                    selected_word,selected_candidate_id,selection_source,
                    language_plan_json,prior_review_state_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    local_date,
                    run_context,
                    state_horizon,
                    result["result_state"],
                    result["status"],
                    result["selected_language"],
                    result["selected_word"],
                    result["selected_candidate_id"],
                    result["selection_source"],
                    _json(plan),
                    _json(review),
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
                SELECT * FROM target_language_word_of_day_evaluations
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
                SELECT * FROM target_language_word_of_day_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        expected = self._result(
            item["local_date"],
            item["language_plan"],
            item["prior_review_state"],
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
        if manifest.get("language_plan") != item["language_plan"]:
            errors.append("language_plan_payload_mismatch")
        if (
            manifest.get("prior_review_state")
            != item["prior_review_state"]
        ):
            errors.append("prior_review_state_payload_mismatch")
        for key in (
            "result_state",
            "status",
            "selected_language",
            "selected_word",
            "selected_candidate_id",
            "selection_source",
        ):
            if item.get(key) != expected.get(key):
                errors.append(key + "_mismatch")
            if item["result"].get(key) != expected.get(key):
                errors.append("result_payload_" + key + "_mismatch")
        for key in (
            "english_vocabulary_selected",
            "source_word_invented",
            "source_gloss_invented",
            "source_pronunciation_invented",
            "retention_credit_awarded",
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
                    SELECT * FROM target_language_word_of_day_evaluations
                    WHERE relation_id=? AND local_date=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT 1
                    """,
                    (relation_id, date_value),
                ).fetchone()
            else:
                row = con.execute(
                    """
                    SELECT * FROM target_language_word_of_day_evaluations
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
                    SELECT * FROM target_language_word_of_day_evaluations
                    WHERE relation_id=? AND local_date=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, date_value, limit_value),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT * FROM target_language_word_of_day_evaluations
                    WHERE relation_id=?
                    ORDER BY local_date DESC,created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, limit_value),
                ).fetchall()
        return [self._item(row) for row in rows]
