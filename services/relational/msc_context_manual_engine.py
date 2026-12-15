"""First-class Context/Manual prior evaluation for Learning Thor reconciliation.

CAP-157 / AUTH-014: validated priors remain context. They are never promoted
into current hidden-state facts and never mutate evidence, relationship, wall,
gate, consent, selection, or calibration authority.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable

from services.ingest.msc_source_tier import require_no_attention_allocation_prior


SCHEMA = "MSC-CONTEXT-MANUAL-ENGINE-1.0"
ERROR = "MSC-RC-CONTEXT-MANUAL-001"
AUTHORITY_LAW = "AUTH-014"


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ContextManualEngine:
    """Evaluate durable Context Store priors without granting state authority."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS context_manual_prior_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    context_key TEXT NOT NULL,
                    context_ids_json TEXT NOT NULL,
                    prior_count INTEGER NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    prior_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_context_manual_prior
                    ON context_manual_prior_evaluations(
                        relation_id,context_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-157",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "RC7",
            "work_type": "STATE MODEL",
            "owner": "Context/Manual/ContextStore",
            "authority_laws": [AUTHORITY_LAW],
            "prior_remains_context": True,
            "prior_is_current_hidden_state_fact": False,
            "downstream_presentation_can_redefine_result": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "evaluation_mutates_current_hidden_state": False,
            "selected_priors_frozen_in_receipt": True,
            "later_prior_addition_invalidates_prior_receipt": False,
        }

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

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

    @staticmethod
    def _prior_manifest_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        try:
            value = json.loads(item["value_json"])
        except (TypeError, ValueError, KeyError) as exc:
            raise ValueError(
                ERROR + ": context record contains invalid value_json"
            ) from exc
        return {
            "context_id": item["context_id"],
            "relation_id": item["relation_id"],
            "context_key": item["context_key"],
            "value": value,
            "source_tier": item["source_tier"],
            "confidence": item["confidence"],
            "source_kind": item["source_kind"],
            "source_ref": item["source_ref"],
            "status": item["status"],
            "created_at": item["created_at"],
            "updated_at": item["updated_at"],
        }

    def _load_priors(
        self,
        *,
        relation_id: str,
        context_key: str,
        context_ids: list[str] | None,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM context_records
                WHERE relation_id=? AND context_key=? AND status='active'
                ORDER BY created_at ASC,context_id ASC
                """,
                (relation_id, context_key),
            ).fetchall()
        if context_ids is not None:
            by_id = {str(row["context_id"]): row for row in rows}
            missing = [item for item in context_ids if item not in by_id]
            if missing:
                raise ValueError(
                    ERROR
                    + ": selected context record is missing, inactive, "
                    + "or belongs to another relation/context key: "
                    + ",".join(missing)
                )
            rows = [by_id[item] for item in context_ids]
        return [self._prior_manifest_item(row) for row in rows]

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        context_key: str,
        context_ids: list[str],
        prior_count: int,
        result_state: str,
        status: str,
        prior_manifest: list[dict[str, Any]],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "context_key": context_key,
            "context_ids": context_ids,
            "prior_count": prior_count,
            "result_state": result_state,
            "status": status,
            "prior_manifest": prior_manifest,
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
        item["prior_manifest"] = json.loads(
            item.pop("prior_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Context/Manual/ContextStore"
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        context_key: str,
        context_ids: Iterable[Any] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor  # evaluation is intentionally read-only over source/state
        relation_id = self._clean(relation_id, 300)
        context_key = self._clean(context_key, 200)
        require_no_attention_allocation_prior(context_key)
        if not relation_id or not context_key:
            raise ValueError(
                ERROR + ": relation_id and context_key are required"
            )
        selected_ids = self._normalize_context_ids(context_ids)
        manifest = self._load_priors(
            relation_id=relation_id,
            context_key=context_key,
            context_ids=selected_ids,
        )
        for item in manifest:
            require_no_attention_allocation_prior(provenance=item)
        ids = [str(item["context_id"]) for item in manifest]
        prior_count = len(manifest)
        if prior_count:
            result_state = "VALIDATED_PRIOR_CONTEXT"
            status = "VALIDATED"
        else:
            result_state = "UNKNOWN_NO_VALIDATED_PRIOR"
            status = "UNKNOWN_NO_DATA"

        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            context_key=context_key,
            context_ids=ids,
            prior_count=prior_count,
            result_state=result_state,
            status=status,
            prior_manifest=manifest,
        )
        fingerprint = self._fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM context_manual_prior_evaluations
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

        evaluation_id = "rel-context-manual-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO context_manual_prior_evaluations(
                    evaluation_id,relation_id,context_key,context_ids_json,
                    prior_count,result_state,status,prior_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    context_key,
                    _json(ids),
                    prior_count,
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
                SELECT * FROM context_manual_prior_evaluations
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
        context_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        params: list[Any] = [relation_id]
        where = "relation_id=?"
        if context_key:
            where += " AND context_key=?"
            params.append(self._clean(context_key, 200))
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM context_manual_prior_evaluations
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
                SELECT * FROM context_manual_prior_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        manifest = item["prior_manifest"]
        ids = item["context_ids"]
        if not isinstance(manifest, list):
            errors.append("prior_manifest_not_array")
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
        if int(item["prior_count"]) != len(manifest):
            errors.append("prior_count_mismatch")

        expected_result = (
            "VALIDATED_PRIOR_CONTEXT"
            if manifest
            else "UNKNOWN_NO_VALIDATED_PRIOR"
        )
        expected_status = "VALIDATED" if manifest else "UNKNOWN_NO_DATA"
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_source_hash = self._source_hash(
            relation_id=item["relation_id"],
            context_key=item["context_key"],
            context_ids=ids,
            prior_count=int(item["prior_count"]),
            result_state=item["result_state"],
            status=item["status"],
            prior_manifest=manifest,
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
