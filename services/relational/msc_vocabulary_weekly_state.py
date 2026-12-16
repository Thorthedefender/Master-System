"""CAP-250 vocabulary weekly-state machine.

Recovered source contract:
- Maintain a persistent weekly vocabulary-learning state.
- Surface today's active/new word(s) and accumulated weekly words.
- Preserve learned/active words across repeated invocations.
- Distinguish NEW_TODAY, ACTIVE_REVIEW, LEARNED/RETAINED, and
  NOT_YET_ASSIGNED.
- Perform deterministic day/week rollover.
- Never invent a word or retention result.
- Keep this Thor-side learning state independent from relationship telemetry.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import uuid
from typing import Any


SCHEMA = "MSC-VOCABULARY-WEEKLY-STATE-1.0"
ERROR = "MSC-VOCABULARY-WEEKLY-STATE-001"
TARGET_LANGUAGES = {"LATVIAN", "GERMAN"}
WORD_STATES = {
    "NEW_TODAY",
    "ACTIVE_REVIEW",
    "LEARNED/RETAINED",
}
VALID_RUN_CONTEXTS = {"MORNING", "REVIEW", "WEEKLY"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3", "derived"}
RETENTION_STATUSES = {
    "CREDITED",
    "NO_CREDIT",
    "PARTIAL",
    "UNKNOWN",
    "UNKNOWN_NO_DATA",
    "MISSCOPED",
    "CONTRADICTION_PRESERVED",
}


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


class VocabularyWeeklyStateEngine:
    """Persist deterministic CAP-250 weekly target-language state."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS vocabulary_weekly_words (
                    relation_id TEXT NOT NULL,
                    week_key TEXT NOT NULL,
                    word_id TEXT NOT NULL,
                    language TEXT NOT NULL,
                    word TEXT NOT NULL,
                    gloss TEXT,
                    introduced_on TEXT NOT NULL,
                    word_state TEXT NOT NULL,
                    word_of_day_evaluation_id TEXT,
                    retention_credit_evaluation_id TEXT,
                    source_ref TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(relation_id,week_key,word_id),
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_vocabulary_weekly_words_scope
                    ON vocabulary_weekly_words(
                        relation_id,week_key,introduced_on,word_id
                    );

                CREATE TABLE IF NOT EXISTS vocabulary_weekly_state_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    week_key TEXT NOT NULL,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    daily_state TEXT NOT NULL,
                    weekly_word_count INTEGER NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_vocabulary_weekly_eval_scope
                    ON vocabulary_weekly_state_evaluations(
                        relation_id,week_key,local_date,created_at DESC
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
    def _week_key(cls, local_date: str) -> str:
        day = datetime.date.fromisoformat(cls._local_date(local_date))
        iso = day.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"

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
    def _normalize_assignment(cls, raw: Any) -> dict[str, Any]:
        if raw is None:
            raw = {"source_available": False}
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": word_assignment must be an object")
        available = raw.get("source_available")
        if not isinstance(available, bool):
            raise ValueError(
                ERROR + ": word_assignment source_available must be boolean"
            )
        if not available:
            return {
                "source_available": False,
                "word_id": None,
                "language": None,
                "word": None,
                "gloss": None,
                "assignment_date": None,
                "word_of_day_evaluation_id": None,
                "source_ref": cls._clean(raw.get("source_ref"), 2000) or None,
                "source_tier": None,
            }

        word_id = cls._clean(raw.get("word_id"), 300)
        language = cls._language(raw.get("language"))
        word = cls._clean(raw.get("word"), 500)
        assignment_date = cls._local_date(raw.get("assignment_date"))
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._tier(raw.get("source_tier"), "word_assignment")
        if not word_id or not language or not word or not source_ref:
            raise ValueError(
                ERROR
                + ": word_assignment word_id/language/word/source_ref required"
            )
        return {
            "source_available": True,
            "word_id": word_id,
            "language": language,
            "word": word,
            "gloss": cls._clean(raw.get("gloss"), 1200) or None,
            "assignment_date": assignment_date,
            "word_of_day_evaluation_id": (
                cls._clean(raw.get("word_of_day_evaluation_id"), 300) or None
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
        }

    @classmethod
    def _normalize_retention_updates(cls, raw: Any) -> dict[str, Any]:
        if raw is None:
            raw = {"source_available": False}
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": retention_updates must be an object")
        available = raw.get("source_available")
        if not isinstance(available, bool):
            raise ValueError(
                ERROR + ": retention_updates source_available must be boolean"
            )
        if not available:
            return {
                "source_available": False,
                "items": [],
                "source_ref": cls._clean(raw.get("source_ref"), 2000) or None,
                "source_tier": None,
            }

        items_raw = raw.get("items")
        if not isinstance(items_raw, list):
            raise ValueError(ERROR + ": retention_updates.items must be a list")
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._tier(raw.get("source_tier"), "retention_updates")
        if not source_ref:
            raise ValueError(
                ERROR + ": retention_updates source_ref is required"
            )

        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for index, item in enumerate(items_raw):
            if not isinstance(item, dict):
                raise ValueError(
                    ERROR + f": retention_updates.items[{index}] must be object"
                )
            word_id = cls._clean(item.get("word_id"), 300)
            status = cls._clean(item.get("status"), 80).upper()
            evaluation_id = cls._clean(
                item.get("retention_credit_evaluation_id"),
                300,
            )
            if not word_id or status not in RETENTION_STATUSES:
                raise ValueError(
                    ERROR
                    + f": retention_updates.items[{index}] invalid word/status"
                )
            if word_id in seen:
                raise ValueError(
                    ERROR + ": retention_updates word_id values must be unique"
                )
            seen.add(word_id)
            items.append(
                {
                    "word_id": word_id,
                    "status": status,
                    "retention_credit_evaluation_id": evaluation_id or None,
                    "source_ref": (
                        cls._clean(item.get("source_ref"), 2000)
                        or source_ref
                    ),
                    "source_tier": (
                        cls._tier(
                            item.get("source_tier"),
                            f"retention_updates.items[{index}]",
                        )
                        if item.get("source_tier") is not None
                        else source_tier
                    ),
                }
            )
        return {
            "source_available": True,
            "items": items,
            "source_ref": source_ref,
            "source_tier": source_tier,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-250",
            "audit_unit": "LT-AUDIT-MIG-250",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT-CORRECTION",
            "source_evidence": [
                "GE_Morning_Repair_Report_2026-09-16",
                "C02",
            ],
            "source_error_code": "GE2-WORD-LEARNING-016",
            "work_type": "UI/LEARNING LOOP",
            "owner": "Growth Learning/Language Micro-Habit",
            "target_languages": ["LATVIAN", "GERMAN"],
            "states": [
                "NEW_TODAY",
                "ACTIVE_REVIEW",
                "LEARNED/RETAINED",
                "NOT_YET_ASSIGNED",
            ],
            "word_assignment_owner": "CAP-180 / transaction 190",
            "retention_credit_owner": "CAP-181 / transaction 191",
            "word_selection_recomputed_here": False,
            "retention_credit_recomputed_here": False,
            "unrelated_replacement_generated": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "automatic_behavior_executed": False,
        }

    @staticmethod
    def _canonical_word(raw: dict[str, Any]) -> dict[str, Any]:
        return {
            "word_id": raw["word_id"],
            "language": raw["language"],
            "word": raw["word"],
            "gloss": raw.get("gloss"),
            "introduced_on": raw["introduced_on"],
            "word_state": raw["word_state"],
            "word_of_day_evaluation_id": raw.get(
                "word_of_day_evaluation_id"
            ),
            "retention_credit_evaluation_id": raw.get(
                "retention_credit_evaluation_id"
            ),
            "source_ref": raw["source_ref"],
            "source_tier": raw["source_tier"],
        }

    @classmethod
    def _transition(
        cls,
        *,
        local_date: str,
        week_key: str,
        state_before: list[dict[str, Any]],
        assignment: dict[str, Any],
        retention_updates: dict[str, Any],
    ) -> dict[str, Any]:
        words = {
            item["word_id"]: dict(cls._canonical_word(item))
            for item in state_before
        }

        # Deterministic day aging within the same ISO week.
        for word in words.values():
            if (
                word["word_state"] == "NEW_TODAY"
                and word["introduced_on"] < local_date
            ):
                word["word_state"] = "ACTIVE_REVIEW"

        assignment_misscoped = False
        assignment_outside_week = False
        if assignment["source_available"]:
            assignment_week = cls._week_key(assignment["assignment_date"])
            if assignment["language"] not in TARGET_LANGUAGES:
                assignment_misscoped = True
            elif assignment_week != week_key:
                assignment_outside_week = True
            else:
                word_id = assignment["word_id"]
                existing = words.get(word_id)
                next_state = (
                    "NEW_TODAY"
                    if assignment["assignment_date"] == local_date
                    else "ACTIVE_REVIEW"
                )
                if existing is not None:
                    if (
                        existing["language"] != assignment["language"]
                        or existing["word"] != assignment["word"]
                    ):
                        assignment_misscoped = True
                    else:
                        # Never demote explicit learned/retained state.
                        if existing["word_state"] != "LEARNED/RETAINED":
                            existing["word_state"] = next_state
                        existing["gloss"] = (
                            assignment["gloss"]
                            if assignment["gloss"] is not None
                            else existing.get("gloss")
                        )
                        existing["word_of_day_evaluation_id"] = (
                            assignment["word_of_day_evaluation_id"]
                            or existing.get("word_of_day_evaluation_id")
                        )
                        existing["source_ref"] = assignment["source_ref"]
                        existing["source_tier"] = assignment["source_tier"]
                else:
                    words[word_id] = {
                        "word_id": word_id,
                        "language": assignment["language"],
                        "word": assignment["word"],
                        "gloss": assignment["gloss"],
                        "introduced_on": assignment["assignment_date"],
                        "word_state": next_state,
                        "word_of_day_evaluation_id": assignment[
                            "word_of_day_evaluation_id"
                        ],
                        "retention_credit_evaluation_id": None,
                        "source_ref": assignment["source_ref"],
                        "source_tier": assignment["source_tier"],
                    }

        unmatched_retention_word_ids: list[str] = []
        credited_word_ids: list[str] = []
        for update in retention_updates["items"]:
            existing = words.get(update["word_id"])
            if existing is None:
                unmatched_retention_word_ids.append(update["word_id"])
                continue
            if update["status"] == "CREDITED":
                existing["word_state"] = "LEARNED/RETAINED"
                existing["retention_credit_evaluation_id"] = update[
                    "retention_credit_evaluation_id"
                ]
                credited_word_ids.append(update["word_id"])
            # Explicit no-credit / partial / unknown never demotes or promotes.

        state_after = sorted(
            (cls._canonical_word(item) for item in words.values()),
            key=lambda item: (item["introduced_on"], item["word_id"]),
        )
        new_today = [
            item for item in state_after
            if item["word_state"] == "NEW_TODAY"
        ]
        active_review = [
            item for item in state_after
            if item["word_state"] == "ACTIVE_REVIEW"
        ]
        learned_retained = [
            item for item in state_after
            if item["word_state"] == "LEARNED/RETAINED"
        ]
        today_active = new_today + active_review

        if assignment_misscoped:
            result_state = "VOCABULARY_ASSIGNMENT_MISSCOPED"
            status = "MISSCOPED"
        elif assignment_outside_week:
            result_state = "VOCABULARY_ASSIGNMENT_OUTSIDE_WEEK"
            status = "MISSCOPED"
        elif unmatched_retention_word_ids:
            result_state = "VOCABULARY_RETENTION_UPDATE_PARTIAL"
            status = "PARTIAL"
        elif not state_after:
            result_state = "VOCABULARY_NOT_YET_ASSIGNED"
            status = "NO_OP"
        else:
            result_state = "VOCABULARY_WEEKLY_STATE_ACTIVE"
            status = "ACTIVE"

        if new_today:
            daily_state = "NEW_TODAY"
        elif active_review:
            daily_state = "ACTIVE_REVIEW"
        elif learned_retained:
            daily_state = "LEARNED/RETAINED"
        else:
            daily_state = "NOT_YET_ASSIGNED"

        return {
            "result_state": result_state,
            "status": status,
            "local_date": local_date,
            "week_key": week_key,
            "daily_state": daily_state,
            "weekly_word_count": len(state_after),
            "today_active_words": today_active,
            "accumulated_weekly_words": state_after,
            "new_today_words": new_today,
            "active_review_words": active_review,
            "learned_retained_words": learned_retained,
            "credited_word_ids": sorted(credited_word_ids),
            "unmatched_retention_word_ids": sorted(
                unmatched_retention_word_ids
            ),
            "assignment_misscoped": assignment_misscoped,
            "assignment_outside_week": assignment_outside_week,
            "previous_week_state_carried_into_current_week": False,
            "unrelated_replacement_generated": False,
            "missing_assignment_fabricated": False,
            "retention_inferred_from_exposure": False,
            "retention_inferred_from_missing_observation": False,
            "word_selection_recomputed": False,
            "retention_credit_recomputed": False,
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
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Language Micro-Habit"
        return item

    def _current_words(
        self,
        relation_id: str,
        week_key: str,
    ) -> list[dict[str, Any]]:
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT relation_id,week_key,word_id,language,word,gloss,
                       introduced_on,word_state,word_of_day_evaluation_id,
                       retention_credit_evaluation_id,source_ref,source_tier
                FROM vocabulary_weekly_words
                WHERE relation_id=? AND week_key=?
                ORDER BY introduced_on ASC,word_id ASC
                """,
                (relation_id, week_key),
            ).fetchall()
        return [self._canonical_word(dict(row)) for row in rows]

    def evaluate(
        self,
        *,
        relation_id: str,
        local_date: str,
        run_context: str,
        state_horizon: str,
        word_assignment: dict[str, Any] | None = None,
        retention_updates: dict[str, Any] | None = None,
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

        week_key = self._week_key(local_date)
        assignment = self._normalize_assignment(word_assignment)
        retention = self._normalize_retention_updates(retention_updates)
        state_before = self._current_words(relation_id, week_key)
        result = self._transition(
            local_date=local_date,
            week_key=week_key,
            state_before=state_before,
            assignment=assignment,
            retention_updates=retention,
        )
        metadata = self._metadata()
        source_manifest = {
            "relation_id": relation_id,
            "local_date": local_date,
            "week_key": week_key,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "state_before": state_before,
            "word_assignment": assignment,
            "retention_updates": retention,
            "source_contract": {
                "capability": "CAP-250",
                "preserve_weekly_word_identity": True,
                "deterministic_day_week_rollover": True,
                "no_unrelated_replacement": True,
                "no_invented_word": True,
                "no_invented_retention": True,
                "thor_side_only": True,
                "relationship_state_is_not_authority": True,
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
                SELECT * FROM vocabulary_weekly_state_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing evaluation failed verification"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "vocabulary-weekly-" + uuid.uuid4().hex
        now = _now()
        with self.store.connect() as con:
            for word in result["accumulated_weekly_words"]:
                con.execute(
                    """
                    INSERT INTO vocabulary_weekly_words(
                        relation_id,week_key,word_id,language,word,gloss,
                        introduced_on,word_state,word_of_day_evaluation_id,
                        retention_credit_evaluation_id,source_ref,source_tier,
                        created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(relation_id,week_key,word_id) DO UPDATE SET
                        language=excluded.language,
                        word=excluded.word,
                        gloss=excluded.gloss,
                        introduced_on=excluded.introduced_on,
                        word_state=excluded.word_state,
                        word_of_day_evaluation_id=
                            excluded.word_of_day_evaluation_id,
                        retention_credit_evaluation_id=
                            excluded.retention_credit_evaluation_id,
                        source_ref=excluded.source_ref,
                        source_tier=excluded.source_tier,
                        updated_at=excluded.updated_at
                    """,
                    (
                        relation_id,
                        week_key,
                        word["word_id"],
                        word["language"],
                        word["word"],
                        word["gloss"],
                        word["introduced_on"],
                        word["word_state"],
                        word["word_of_day_evaluation_id"],
                        word["retention_credit_evaluation_id"],
                        word["source_ref"],
                        word["source_tier"],
                        now,
                        now,
                    ),
                )
            con.execute(
                """
                INSERT INTO vocabulary_weekly_state_evaluations(
                    evaluation_id,relation_id,local_date,week_key,run_context,
                    state_horizon,result_state,status,daily_state,
                    weekly_word_count,result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    local_date,
                    week_key,
                    run_context,
                    state_horizon,
                    result["result_state"],
                    result["status"],
                    result["daily_state"],
                    result["weekly_word_count"],
                    _json(result),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    now,
                ),
            )
            row = con.execute(
                """
                SELECT * FROM vocabulary_weekly_state_evaluations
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
                SELECT * FROM vocabulary_weekly_state_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        manifest = item["source_manifest"]
        expected = self._transition(
            local_date=manifest["local_date"],
            week_key=manifest["week_key"],
            state_before=manifest["state_before"],
            assignment=manifest["word_assignment"],
            retention_updates=manifest["retention_updates"],
        )
        expected_hash = _sha(
            {"source_manifest": manifest, "result": item["result"]}
        )
        expected_fingerprint = _sha(
            {"source_manifest": manifest, "metadata": item["metadata"]}
        )
        errors: list[str] = []
        for key in (
            "relation_id",
            "local_date",
            "week_key",
            "run_context",
            "state_horizon",
        ):
            if manifest.get(key) != item.get(key):
                errors.append(key + "_mismatch")
        for key in (
            "result_state",
            "status",
            "daily_state",
            "weekly_word_count",
        ):
            if item.get(key) != expected.get(key):
                errors.append(key + "_mismatch")
            if item["result"].get(key) != expected.get(key):
                errors.append("result_payload_" + key + "_mismatch")
        if item["result"] != expected:
            errors.append("result_payload_mismatch")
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
            "errors": sorted(set(errors)),
        }

    def latest_evaluation(
        self,
        relation_id: str,
        *,
        local_date: str | None = None,
        week_key: str | None = None,
    ) -> dict[str, Any] | None:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        params: list[Any] = [relation_id]
        filters = ["relation_id=?"]
        if local_date:
            filters.append("local_date=?")
            params.append(self._local_date(local_date))
        if week_key:
            filters.append("week_key=?")
            params.append(self._clean(week_key, 20))
        sql = (
            "SELECT * FROM vocabulary_weekly_state_evaluations WHERE "
            + " AND ".join(filters)
            + " ORDER BY created_at DESC,evaluation_id DESC LIMIT 1"
        )
        with self.store.connect() as con:
            row = con.execute(sql, params).fetchone()
        return self._item(row) if row is not None else None

    def list_evaluations(
        self,
        relation_id: str,
        *,
        local_date: str | None = None,
        week_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        params: list[Any] = [relation_id]
        filters = ["relation_id=?"]
        if local_date:
            filters.append("local_date=?")
            params.append(self._local_date(local_date))
        if week_key:
            filters.append("week_key=?")
            params.append(self._clean(week_key, 20))
        params.append(limit)
        sql = (
            "SELECT * FROM vocabulary_weekly_state_evaluations WHERE "
            + " AND ".join(filters)
            + " ORDER BY created_at DESC,evaluation_id DESC LIMIT ?"
        )
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]

    def current_week_state(
        self,
        relation_id: str,
        *,
        local_date: str | None = None,
        week_key: str | None = None,
    ) -> dict[str, Any]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        if week_key is None:
            if local_date is None:
                raise ValueError(
                    ERROR + ": local_date or week_key is required"
                )
            week_key = self._week_key(local_date)
        week_key = self._clean(week_key, 20)
        words = self._current_words(relation_id, week_key)
        return {
            "schema": SCHEMA,
            "relation_id": relation_id,
            "week_key": week_key,
            "weekly_word_count": len(words),
            "accumulated_weekly_words": words,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
        }
