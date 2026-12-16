"""First-class communication-style prior engine for CAP-158 reconciliation.

CAP-158 consumes only explicitly validated style history. AUTH-014 keeps the
result contextual: a style prior is not a current hidden-state fact and cannot
mutate relationship, wall, gate, consent, selection, preference, or ordinary-
life state.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable


SCHEMA = "MSC-COMMUNICATION-STYLE-PRIOR-1.0"
ERROR = "MSC-RC-COMMUNICATION-STYLE-001"
AUTHORITY_LAW = "AUTH-014"
CONTEXT_KEY_PREFIX = "communication_style."


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CommunicationStylePriorEngine:
    """Evaluate validated communication-style history without inventing style."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS communication_style_prior_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    style_key TEXT NOT NULL,
                    context_key TEXT NOT NULL,
                    context_ids_json TEXT NOT NULL,
                    history_count INTEGER NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    style_history_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_communication_style_prior
                    ON communication_style_prior_evaluations(
                        relation_id,style_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-158",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "Context/Manual",
            "work_type": "ENGINE",
            "owner": "Context/Manual/StyleModel",
            "authority_laws": [AUTHORITY_LAW],
            "validated_style_history_required": True,
            "raw_message_style_inference_allowed": False,
            "unvalidated_context_can_become_style_prior": False,
            "style_prior_remains_context": True,
            "style_prior_is_current_hidden_state_fact": False,
            "downstream_presentation_can_redefine_result": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "evaluation_mutates_current_hidden_state": False,
            "evaluation_mutates_autonomy_preference": False,
            "evaluation_mutates_ordinary_life_pattern": False,
            "selected_style_history_frozen_in_receipt": True,
            "later_style_history_invalidates_prior_receipt": False,
        }

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _normalize_style_key(cls, value: Any) -> str:
        style_key = cls._clean(value, 120)
        if not style_key:
            raise ValueError(ERROR + ": style_key is required")
        if any(ch.isspace() for ch in style_key):
            raise ValueError(ERROR + ": style_key cannot contain whitespace")
        return style_key

    @classmethod
    def _context_key(cls, style_key: str) -> str:
        return CONTEXT_KEY_PREFIX + style_key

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
    def _manifest_item(cls, row: Any, *, style_key: str) -> dict[str, Any] | None:
        item = dict(row)
        try:
            value = json.loads(item["value_json"])
        except (TypeError, ValueError, KeyError) as exc:
            raise ValueError(
                ERROR + ": style history contains invalid value_json"
            ) from exc
        if not isinstance(value, dict):
            return None
        if value.get("validated_style_history") is not True:
            return None
        if cls._clean(value.get("style_key"), 120) != style_key:
            return None
        if "style_value" not in value:
            return None
        return {
            "context_id": item["context_id"],
            "relation_id": item["relation_id"],
            "context_key": item["context_key"],
            "style_key": style_key,
            "style_value": value.get("style_value"),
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
        style_key: str,
        context_ids: list[str] | None,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        context_key = self._context_key(style_key)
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
            prior = self._manifest_item(row, style_key=style_key)
            if prior is not None:
                manifested.append(prior)
                by_id[str(prior["context_id"])] = prior

        if context_ids is not None:
            missing = [item for item in context_ids if item not in by_id]
            if missing:
                raise ValueError(
                    ERROR
                    + ": selected context record is missing, inactive, "
                    + "unvalidated, or belongs to another relation/style key: "
                    + ",".join(missing)
                )
            manifested = [by_id[item] for item in context_ids]
        return manifested

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        style_key: str,
        context_key: str,
        context_ids: list[str],
        history_count: int,
        result_state: str,
        status: str,
        history_manifest: list[dict[str, Any]],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "style_key": style_key,
            "context_key": context_key,
            "context_ids": context_ids,
            "history_count": history_count,
            "result_state": result_state,
            "status": status,
            "style_history_manifest": history_manifest,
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
        item["style_history_manifest"] = json.loads(
            item.pop("style_history_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Context/Manual/StyleModel"
        item["style_prior"] = [
            {
                "context_id": prior.get("context_id"),
                "style_value": prior.get("style_value"),
                "confidence": prior.get("confidence"),
                "source_tier": prior.get("source_tier"),
                "source_ref": prior.get("source_ref"),
            }
            for prior in item["style_history_manifest"]
            if isinstance(prior, dict)
        ]
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        style_key: str,
        context_ids: Iterable[Any] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        style_key = self._normalize_style_key(style_key)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        selected_ids = self._normalize_context_ids(context_ids)
        context_key = self._context_key(style_key)
        manifest = self._load_history(
            relation_id=relation_id,
            style_key=style_key,
            context_ids=selected_ids,
        )
        ids = [str(item["context_id"]) for item in manifest]
        history_count = len(manifest)
        if history_count:
            result_state = "VALIDATED_COMMUNICATION_STYLE_PRIOR"
            status = "VALIDATED"
        else:
            result_state = "UNKNOWN_NO_VALIDATED_STYLE_HISTORY"
            status = "UNKNOWN_NO_DATA"

        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            style_key=style_key,
            context_key=context_key,
            context_ids=ids,
            history_count=history_count,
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
                SELECT * FROM communication_style_prior_evaluations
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

        evaluation_id = "rel-style-prior-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO communication_style_prior_evaluations(
                    evaluation_id,relation_id,style_key,context_key,
                    context_ids_json,history_count,result_state,status,
                    style_history_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    style_key,
                    context_key,
                    _json(ids),
                    history_count,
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
                SELECT * FROM communication_style_prior_evaluations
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
        style_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        params: list[Any] = [relation_id]
        where = "relation_id=?"
        if style_key:
            where += " AND style_key=?"
            params.append(self._normalize_style_key(style_key))
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM communication_style_prior_evaluations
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
                SELECT * FROM communication_style_prior_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        manifest = item["style_history_manifest"]
        ids = item["context_ids"]
        if not isinstance(manifest, list):
            errors.append("style_history_manifest_not_array")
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

        expected_result = (
            "VALIDATED_COMMUNICATION_STYLE_PRIOR"
            if manifest
            else "UNKNOWN_NO_VALIDATED_STYLE_HISTORY"
        )
        expected_status = "VALIDATED" if manifest else "UNKNOWN_NO_DATA"
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        expected_context_key = self._context_key(item["style_key"])
        if item["context_key"] != expected_context_key:
            errors.append("context_key_mismatch")

        for prior in manifest:
            if not isinstance(prior, dict):
                errors.append("style_history_item_not_object")
                continue
            value = prior.get("value")
            if (
                not isinstance(value, dict)
                or value.get("validated_style_history") is not True
                or self._clean(value.get("style_key"), 120) != item["style_key"]
                or "style_value" not in value
            ):
                errors.append("invalid_validated_style_history_item")

        expected_source_hash = self._source_hash(
            relation_id=item["relation_id"],
            style_key=item["style_key"],
            context_key=item["context_key"],
            context_ids=ids,
            history_count=int(item["history_count"]),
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
