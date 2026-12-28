"""CAP-182 source-bounded Growth acceptance-score feedback.

Recovered contract:
- Triggered when the owner rates Growth Engine output.
- Preserves the source project's 0-10 acceptance scale and concrete defects.
- Acceptance feedback tunes Growth/runtime completeness, not relational state.
- Does not perform CAP-183 accepted-system freeze or automatic repair.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import uuid
from typing import Any


SCHEMA = "MSC-GROWTH-ACCEPTANCE-FEEDBACK-1.0"
ERROR = "MSC-GROWTH-ACCEPTANCE-FEEDBACK-001"
VALID_RUN_CONTEXTS = {
    "OWNER_REVIEW",
    "REPAIR_REVIEW",
    "ACCEPTANCE_REVIEW",
}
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


class GrowthAcceptanceFeedbackEngine:
    """Persist owner acceptance ratings and source-explicit repair defects."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS growth_acceptance_feedback_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    subject_key TEXT NOT NULL,
                    subject_version TEXT,
                    rating REAL NOT NULL,
                    previous_rating REAL,
                    rating_delta REAL,
                    progression_state TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    defect_count INTEGER NOT NULL,
                    concrete_defects_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_growth_acceptance_relation_subject_day
                    ON growth_acceptance_feedback_evaluations(
                        relation_id,subject_key,local_date,created_at DESC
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
    def _rating(cls, value: Any) -> float:
        if isinstance(value, bool):
            raise ValueError(ERROR + ": rating must be numeric")
        try:
            rating = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(ERROR + ": rating must be numeric") from exc
        if not 0.0 <= rating <= 10.0:
            raise ValueError(ERROR + ": rating must be between 0 and 10")
        return round(rating, 4)

    @classmethod
    def _tier(cls, value: Any) -> str:
        tier = cls._clean(value, 30).lower()
        if tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": source_tier is unsupported")
        return tier

    @classmethod
    def _defects(cls, raw: Any) -> list[dict[str, Any]]:
        if raw is None:
            return []
        if not isinstance(raw, list):
            raise ValueError(ERROR + ": concrete_defects must be a list")

        items: list[dict[str, Any]] = []
        ids: set[str] = set()
        for index, value in enumerate(raw):
            if isinstance(value, str):
                detail = cls._clean(value, 4000)
                if not detail:
                    raise ValueError(
                        ERROR + f": concrete_defects[{index}] is empty"
                    )
                item = {
                    "defect_id": f"defect-{index + 1}",
                    "summary": detail[:500],
                    "component": None,
                    "detail": detail,
                }
            elif isinstance(value, dict):
                defect_id = (
                    cls._clean(value.get("defect_id"), 300)
                    or f"defect-{index + 1}"
                )
                summary = cls._clean(value.get("summary"), 500)
                detail = cls._clean(value.get("detail"), 4000)
                component = cls._clean(value.get("component"), 300) or None
                if not summary and not detail:
                    raise ValueError(
                        ERROR
                        + f": concrete_defects[{index}] requires summary or detail"
                    )
                item = {
                    "defect_id": defect_id,
                    "summary": summary or detail[:500],
                    "component": component,
                    "detail": detail or summary,
                }
            else:
                raise ValueError(
                    ERROR
                    + f": concrete_defects[{index}] must be string or object"
                )

            if item["defect_id"] in ids:
                raise ValueError(
                    ERROR + ": concrete defect identifiers must be unique"
                )
            ids.add(item["defect_id"])
            items.append(item)
        return items

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-182",
            "audit_unit": "LT-AUDIT-MIG-182",
            "source_status": "CURRENT",
            "source_discovery_state": "REPEATED-BEHAVIOR",
            "source_evidence": ["C02", "C03", "CO-044", "VER-027"],
            "work_type": "LEARNING LOOP",
            "owner": "Growth Learning/Repair Feedback",
            "foundation_transactions": [12],
            "trigger": "user rates output",
            "reads": ["rating", "concrete defects"],
            "source_rating_scale": "0-10",
            "source_acceptance_progression": [4, 7, 8, 9, 9.5, 9.9],
            "rating_tunes_runtime_completeness": True,
            "rating_moves_relational_state": False,
            "relational_score_normalization_performed": False,
            "concrete_defects_required_to_claim_defect": True,
            "defects_invented": False,
            "automatic_repair_executed": False,
            "accepted_system_freeze_owner": "CAP-183 / transaction 193",
            "accepted_system_freeze_applied_here": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "automatic_behavior_executed": False,
        }

    def _previous_rating(
        self,
        relation_id: str,
        subject_key: str,
        local_date: str,
    ) -> float | None:
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT rating
                FROM growth_acceptance_feedback_evaluations
                WHERE relation_id=? AND subject_key=? AND local_date<=?
                ORDER BY local_date DESC, created_at DESC
                LIMIT 1
                """,
                (relation_id, subject_key, local_date),
            ).fetchone()
        return None if row is None else float(row["rating"])

    @staticmethod
    def _progression(
        rating: float,
        previous_rating: float | None,
    ) -> tuple[str, float | None]:
        if previous_rating is None:
            return "FIRST_RATING", None
        delta = round(rating - previous_rating, 4)
        if delta > 0:
            return "IMPROVED", delta
        if delta < 0:
            return "REGRESSED", delta
        return "UNCHANGED", 0.0

    @staticmethod
    def _result(
        *,
        rating: float,
        previous_rating: float | None,
        rating_delta: float | None,
        progression_state: str,
        defects: list[dict[str, Any]],
    ) -> dict[str, Any]:
        has_defects = bool(defects)
        return {
            "result_state": (
                "GROWTH_ACCEPTANCE_REPAIR_FEEDBACK_RECORDED"
                if has_defects
                else "GROWTH_ACCEPTANCE_SCORE_FEEDBACK_RECORDED"
            ),
            "status": "REPAIR_FEEDBACK" if has_defects else "SCORE_RECORDED",
            "rating": rating,
            "rating_scale": "0-10",
            "previous_rating": previous_rating,
            "rating_delta": rating_delta,
            "progression_state": progression_state,
            "defect_count": len(defects),
            "repair_review_signal": has_defects,
            "runtime_completeness_feedback": True,
            "relational_score_normalization_performed": False,
            "relational_state_movement": False,
            "defects_invented": False,
            "automatic_repair_executed": False,
            "accepted_system_freeze_applied": False,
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
        item["concrete_defects"] = json.loads(
            item.pop("concrete_defects_json")
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Repair Feedback"
        item["rating"] = float(item["rating"])
        if item["previous_rating"] is not None:
            item["previous_rating"] = float(item["previous_rating"])
        if item["rating_delta"] is not None:
            item["rating_delta"] = float(item["rating_delta"])
        item["relationship_state_mutated"] = False
        item["counterpart_state_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        local_date: str,
        run_context: str,
        state_horizon: str,
        subject_key: str,
        rating: Any,
        concrete_defects: Any,
        source_ref: str,
        source_tier: str,
        subject_version: str | None = None,
        note: str = "",
        actor: str = "owner",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        local_date = self._local_date(local_date)
        run_context = self._clean(run_context, 40).upper()
        state_horizon = self._clean(state_horizon, 300)
        subject_key = self._clean(subject_key, 300)
        subject_version = self._clean(subject_version, 300) or None
        source_ref = self._clean(source_ref, 2000)
        source_tier = self._tier(source_tier)
        rating_value = self._rating(rating)
        defects = self._defects(concrete_defects)

        if not relation_id or not state_horizon or not subject_key or not source_ref:
            raise ValueError(
                ERROR
                + ": relation_id, state_horizon, subject_key, and source_ref are required"
            )
        if run_context not in VALID_RUN_CONTEXTS:
            raise ValueError(ERROR + ": run_context is unsupported")
        self.store.get_relation(relation_id)

        previous_rating = self._previous_rating(
            relation_id,
            subject_key,
            local_date,
        )
        progression_state, rating_delta = self._progression(
            rating_value,
            previous_rating,
        )
        result = self._result(
            rating=rating_value,
            previous_rating=previous_rating,
            rating_delta=rating_delta,
            progression_state=progression_state,
            defects=defects,
        )
        metadata = self._metadata()
        source_manifest = {
            "relation_id": relation_id,
            "local_date": local_date,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "subject_key": subject_key,
            "subject_version": subject_version,
            "rating": rating_value,
            "rating_scale": "0-10",
            "concrete_defects": defects,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_contract": {
                "capability": "CAP-182",
                "trigger": "user rates output",
                "rating_drives_runtime_completeness_feedback": True,
                "rating_moves_relational_state": False,
                "concrete_defects_are_source_explicit_only": True,
                "automatic_repair_forbidden": True,
                "accepted_system_freeze_owned_by_cap_183": True,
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
            existing = con.execute(
                """
                SELECT * FROM growth_acceptance_feedback_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if existing is not None:
            item = self._item(existing)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing evaluation failed verification"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "growth-acceptance-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO growth_acceptance_feedback_evaluations(
                    evaluation_id,relation_id,local_date,run_context,
                    state_horizon,subject_key,subject_version,rating,
                    previous_rating,rating_delta,progression_state,
                    result_state,status,defect_count,concrete_defects_json,
                    result_json,source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    local_date,
                    run_context,
                    state_horizon,
                    subject_key,
                    subject_version,
                    rating_value,
                    previous_rating,
                    rating_delta,
                    progression_state,
                    result["result_state"],
                    result["status"],
                    len(defects),
                    _json(defects),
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
                SELECT * FROM growth_acceptance_feedback_evaluations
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
                SELECT * FROM growth_acceptance_feedback_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        expected = self._result(
            rating=item["rating"],
            previous_rating=item["previous_rating"],
            rating_delta=item["rating_delta"],
            progression_state=item["progression_state"],
            defects=item["concrete_defects"],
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
            "subject_key",
            "subject_version",
            "rating",
        ):
            if manifest.get(key) != item.get(key):
                errors.append("SOURCE_MANIFEST_ROW_MISMATCH:" + key)
        if manifest.get("concrete_defects") != item["concrete_defects"]:
            errors.append("SOURCE_MANIFEST_ROW_MISMATCH:concrete_defects")
        if expected != item["result"]:
            errors.append("RESULT_MISMATCH")
        if item["result_state"] != expected["result_state"]:
            errors.append("RESULT_STATE_MISMATCH")
        if item["status"] != expected["status"]:
            errors.append("STATUS_MISMATCH")
        if item["defect_count"] != len(item["concrete_defects"]):
            errors.append("DEFECT_COUNT_MISMATCH")
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("SOURCE_MANIFEST_HASH_MISMATCH")
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("FINGERPRINT_MISMATCH")
        if item["metadata"] != self._metadata():
            errors.append("METADATA_MISMATCH")
        if item["result"].get("relational_state_movement") is not False:
            errors.append("RELATIONAL_STATE_FIREWALL")
        if item["result"].get("automatic_repair_executed") is not False:
            errors.append("AUTOMATIC_REPAIR_FIREWALL")
        if item["result"].get("accepted_system_freeze_applied") is not False:
            errors.append("CAP183_SCOPE_FIREWALL")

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
        subject_key: str | None = None,
        local_date: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(1000, int(limit)))
        clauses = ["relation_id=?"]
        params: list[Any] = [relation_id]
        if subject_key is not None:
            key = self._clean(subject_key, 300)
            if not key:
                raise ValueError(ERROR + ": subject_key is empty")
            clauses.append("subject_key=?")
            params.append(key)
        if local_date is not None:
            clauses.append("local_date=?")
            params.append(self._local_date(local_date))
        params.append(limit)
        query = (
            "SELECT * FROM growth_acceptance_feedback_evaluations WHERE "
            + " AND ".join(clauses)
            + " ORDER BY local_date DESC, created_at DESC LIMIT ?"
        )
        with self.store.connect() as con:
            rows = con.execute(query, params).fetchall()
        return [self._item(row) for row in rows]

    def latest_evaluation(
        self,
        relation_id: str,
        *,
        subject_key: str | None = None,
        local_date: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_evaluations(
            relation_id,
            subject_key=subject_key,
            local_date=local_date,
            limit=1,
        )
        return items[0] if items else None

    def progression(
        self,
        relation_id: str,
        *,
        subject_key: str,
        limit: int = 200,
    ) -> dict[str, Any]:
        key = self._clean(subject_key, 300)
        if not key:
            raise ValueError(ERROR + ": subject_key is required")
        items = self.list_evaluations(
            relation_id,
            subject_key=key,
            limit=limit,
        )
        chronological = list(reversed(items))
        return {
            "schema": SCHEMA,
            "relation_id": relation_id,
            "subject_key": key,
            "ratings": [
                {
                    "evaluation_id": item["evaluation_id"],
                    "local_date": item["local_date"],
                    "rating": item["rating"],
                    "progression_state": item["progression_state"],
                    "defect_count": item["defect_count"],
                }
                for item in chronological
            ],
            "rating_scale": "0-10",
            "source_acceptance_progression": [4, 7, 8, 9, 9.5, 9.9],
            "runtime_completeness_feedback": True,
            "relational_state_movement": False,
            "accepted_system_freeze_applied": False,
        }
