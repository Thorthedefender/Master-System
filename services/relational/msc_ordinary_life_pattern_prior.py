"""First-class ordinary-life pattern prior engine for CAP-160.

CAP-160 is REPEATED-BEHAVIOR over longitudinal routines from C01/C04.
AUTH-014 keeps any resulting pattern contextual: it is not current activity,
availability, intent, relationship state, consent, or hidden-state truth.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable


SCHEMA = "MSC-ORDINARY-LIFE-PATTERN-PRIOR-1.0"
ERROR = "MSC-RC-ORDINARY-LIFE-PATTERN-001"
AUTHORITY_LAW = "AUTH-014"
CONTEXT_KEY_PREFIX = "ordinary_life_pattern."
MIN_LONGITUDINAL_ANCHORS = 2


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class OrdinaryLifePatternPriorEngine:
    """Evaluate validated longitudinal routines without promoting recent events."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS ordinary_life_pattern_prior_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    pattern_key TEXT NOT NULL,
                    context_key TEXT NOT NULL,
                    context_ids_json TEXT NOT NULL,
                    history_count INTEGER NOT NULL,
                    longitudinal_anchor_count INTEGER NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    routine_history_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_ordinary_life_pattern_prior
                    ON ordinary_life_pattern_prior_evaluations(
                        relation_id,pattern_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-160",
            "source_contract_class": "REPEATED-BEHAVIOR",
            "source_clusters": ["C01", "C04"],
            "work_type": "ENGINE",
            "owner": "Context/Manual/OrdinaryLifeModel",
            "authority_laws": [AUTHORITY_LAW],
            "validated_longitudinal_routine_required": True,
            "minimum_longitudinal_anchors": MIN_LONGITUDINAL_ANCHORS,
            "single_recent_event_can_define_pattern": False,
            "raw_message_pattern_inference_allowed": False,
            "unvalidated_context_can_become_pattern_prior": False,
            "pattern_prior_remains_context": True,
            "pattern_prior_is_current_hidden_state_fact": False,
            "pattern_prior_is_current_activity": False,
            "pattern_prior_is_current_availability": False,
            "pattern_prior_is_current_intent": False,
            "pattern_prior_is_consent": False,
            "downstream_presentation_can_redefine_result": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "evaluation_mutates_current_hidden_state": False,
            "evaluation_mutates_communication_style": False,
            "evaluation_mutates_autonomy_preference": False,
            "selected_routine_history_frozen_in_receipt": True,
            "later_routine_history_invalidates_prior_receipt": False,
        }

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _normalize_pattern_key(cls, value: Any) -> str:
        pattern_key = cls._clean(value, 120)
        if not pattern_key:
            raise ValueError(ERROR + ": pattern_key is required")
        if any(ch.isspace() for ch in pattern_key):
            raise ValueError(ERROR + ": pattern_key cannot contain whitespace")
        return pattern_key

    @classmethod
    def _context_key(cls, pattern_key: str) -> str:
        return CONTEXT_KEY_PREFIX + pattern_key

    def _normalize_context_ids(
        self,
        context_ids: Iterable[Any] | None,
    ) -> list[str] | None:
        if context_ids is None:
            return None
        if isinstance(context_ids, (str, bytes)):
            raise ValueError(ERROR + ": context_ids must be an array")
        normalized = sorted(
            {
                self._clean(item, 300)
                for item in context_ids
                if self._clean(item, 300)
            }
        )
        if not normalized:
            raise ValueError(
                ERROR + ": explicit context_ids selection cannot be empty"
            )
        return normalized

    @classmethod
    def _manifest_item(
        cls,
        row: Any,
        *,
        pattern_key: str,
    ) -> dict[str, Any] | None:
        item = dict(row)
        try:
            value = json.loads(item["value_json"])
        except (TypeError, ValueError, KeyError) as exc:
            raise ValueError(
                ERROR + ": routine history contains invalid value_json"
            ) from exc
        if not isinstance(value, dict):
            return None
        if value.get("validated_longitudinal_routine") is not True:
            return None
        if cls._clean(value.get("pattern_key"), 120) != pattern_key:
            return None
        if "pattern_value" not in value:
            return None
        try:
            anchor_count = int(value.get("longitudinal_anchor_count", 0))
        except (TypeError, ValueError) as exc:
            raise ValueError(
                ERROR + ": longitudinal_anchor_count must be an integer"
            ) from exc
        if anchor_count < 1:
            return None
        return {
            "context_id": item["context_id"],
            "relation_id": item["relation_id"],
            "context_key": item["context_key"],
            "pattern_key": pattern_key,
            "pattern_value": value.get("pattern_value"),
            "longitudinal_anchor_count": anchor_count,
            "validation_basis": value.get("validation_basis"),
            "value": value,
            "source_tier": item["source_tier"],
            "confidence": item["confidence"],
            "source_kind": item["source_kind"],
            "source_ref": item["source_ref"],
            "status": item["status"],
            "created_at": item["created_at"],
            "updated_at": item["updated_at"],
        }

    def _load_history(
        self,
        *,
        relation_id: str,
        pattern_key: str,
        context_ids: list[str] | None,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        context_key = self._context_key(pattern_key)
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM context_records
                WHERE relation_id=? AND context_key=? AND status='active'
                ORDER BY created_at ASC,context_id ASC
                """,
                (relation_id, context_key),
            ).fetchall()

        manifested: list[dict[str, Any]] = []
        by_id: dict[str, dict[str, Any]] = {}
        for row in rows:
            prior = self._manifest_item(row, pattern_key=pattern_key)
            if prior is not None:
                manifested.append(prior)
                by_id[str(prior["context_id"])] = prior

        if context_ids is not None:
            missing = [item for item in context_ids if item not in by_id]
            if missing:
                raise ValueError(
                    ERROR
                    + ": selected context record is missing, inactive, "
                    + "unvalidated, or belongs to another relation/pattern key: "
                    + ",".join(missing)
                )
            manifested = [by_id[item] for item in context_ids]
        return manifested

    @staticmethod
    def _result(history_count: int, anchor_count: int) -> tuple[str, str]:
        if history_count == 0:
            return "UNKNOWN_NO_LONGITUDINAL_ROUTINE_HISTORY", "UNKNOWN_NO_DATA"
        if anchor_count < MIN_LONGITUDINAL_ANCHORS:
            return (
                "UNKNOWN_INSUFFICIENT_LONGITUDINAL_ROUTINE_HISTORY",
                "UNKNOWN_INSUFFICIENT_HISTORY",
            )
        return "VALIDATED_ORDINARY_LIFE_PATTERN_PRIOR", "VALIDATED"

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        pattern_key: str,
        context_key: str,
        context_ids: list[str],
        history_count: int,
        longitudinal_anchor_count: int,
        result_state: str,
        status: str,
        history_manifest: list[dict[str, Any]],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "pattern_key": pattern_key,
            "context_key": context_key,
            "context_ids": context_ids,
            "history_count": history_count,
            "longitudinal_anchor_count": longitudinal_anchor_count,
            "result_state": result_state,
            "status": status,
            "routine_history_manifest": history_manifest,
        }
        return hashlib.sha256(_json(payload).encode("utf-8")).hexdigest()

    @staticmethod
    def _fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["context_ids"] = json.loads(item.pop("context_ids_json"))
        item["routine_history_manifest"] = json.loads(
            item.pop("routine_history_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Context/Manual/OrdinaryLifeModel"
        item["pattern_prior"] = [
            {
                "context_id": prior.get("context_id"),
                "pattern_value": prior.get("pattern_value"),
                "longitudinal_anchor_count": prior.get(
                    "longitudinal_anchor_count"
                ),
                "confidence": prior.get("confidence"),
                "source_tier": prior.get("source_tier"),
                "source_ref": prior.get("source_ref"),
            }
            for prior in item["routine_history_manifest"]
            if isinstance(prior, dict)
        ]
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        pattern_key: str,
        context_ids: Iterable[Any] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        pattern_key = self._normalize_pattern_key(pattern_key)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        selected_ids = self._normalize_context_ids(context_ids)
        context_key = self._context_key(pattern_key)
        manifest = self._load_history(
            relation_id=relation_id,
            pattern_key=pattern_key,
            context_ids=selected_ids,
        )
        ids = [str(item["context_id"]) for item in manifest]
        history_count = len(manifest)
        anchor_count = sum(
            int(item["longitudinal_anchor_count"]) for item in manifest
        )
        result_state, status = self._result(history_count, anchor_count)

        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            pattern_key=pattern_key,
            context_key=context_key,
            context_ids=ids,
            history_count=history_count,
            longitudinal_anchor_count=anchor_count,
            result_state=result_state,
            status=status,
            history_manifest=manifest,
        )
        fingerprint = self._fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM ordinary_life_pattern_prior_evaluations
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

        evaluation_id = "rel-ordinary-life-pattern-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO ordinary_life_pattern_prior_evaluations(
                    evaluation_id,relation_id,pattern_key,context_key,
                    context_ids_json,history_count,longitudinal_anchor_count,
                    result_state,status,routine_history_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    pattern_key,
                    context_key,
                    _json(ids),
                    history_count,
                    anchor_count,
                    result_state,
                    status,
                    _json(manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    _now(),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM ordinary_life_pattern_prior_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        item["deduplicated"] = False
        return item

    def list_evaluations(
        self,
        relation_id: str,
        *,
        pattern_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        params: list[Any] = [relation_id]
        where = "relation_id=?"
        if pattern_key:
            where += " AND pattern_key=?"
            params.append(self._normalize_pattern_key(pattern_key))
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM ordinary_life_pattern_prior_evaluations
                WHERE {where}
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        return [self._item(row) for row in rows]

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM ordinary_life_pattern_prior_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        manifest = item["routine_history_manifest"]
        ids = item["context_ids"]
        if not isinstance(manifest, list):
            errors.append("routine_history_manifest_not_array")
            manifest = []
        if not isinstance(ids, list):
            errors.append("context_ids_not_array")
            ids = []
        manifest_ids = [
            str(prior.get("context_id") or "")
            for prior in manifest
            if isinstance(prior, dict)
        ]
        if ids != manifest_ids:
            errors.append("context_ids_manifest_mismatch")
        if int(item["history_count"]) != len(manifest):
            errors.append("history_count_mismatch")

        computed_anchors = 0
        for prior in manifest:
            if not isinstance(prior, dict):
                errors.append("routine_history_item_not_object")
                continue
            value = prior.get("value")
            try:
                prior_anchors = int(prior.get("longitudinal_anchor_count", 0))
            except (TypeError, ValueError):
                prior_anchors = 0
                errors.append("invalid_longitudinal_anchor_count")
            computed_anchors += max(0, prior_anchors)
            if (
                not isinstance(value, dict)
                or value.get("validated_longitudinal_routine") is not True
                or self._clean(value.get("pattern_key"), 120)
                != item["pattern_key"]
                or "pattern_value" not in value
                or prior_anchors < 1
            ):
                errors.append("invalid_validated_longitudinal_routine_item")
        if int(item["longitudinal_anchor_count"]) != computed_anchors:
            errors.append("longitudinal_anchor_count_mismatch")

        expected_result, expected_status = self._result(
            len(manifest),
            computed_anchors,
        )
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        expected_context_key = self._context_key(item["pattern_key"])
        if item["context_key"] != expected_context_key:
            errors.append("context_key_mismatch")

        expected_source_hash = self._source_hash(
            relation_id=item["relation_id"],
            pattern_key=item["pattern_key"],
            context_key=item["context_key"],
            context_ids=ids,
            history_count=int(item["history_count"]),
            longitudinal_anchor_count=int(item["longitudinal_anchor_count"]),
            result_state=item["result_state"],
            status=item["status"],
            history_manifest=manifest,
        )
        if item["source_manifest_sha256"] != expected_source_hash:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            source_manifest_sha256=expected_source_hash,
            metadata=item["metadata"],
        )
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("evaluation_fingerprint_mismatch")
        return {
            "ok": not errors,
            "schema": SCHEMA,
            "evaluation_id": evaluation_id,
            "authority_law": AUTHORITY_LAW,
            "errors": errors,
        }
