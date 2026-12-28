"""Experimental Dyadic Attention Priority candidate engine for CAP-161.

CAP-161 / AUTH-014: the Interaction-Priority Allocation construct remains a
Tier-2 Context/Manual candidate over validated multi-chat evidence. It tests
preferential continuation under competing social channels but cannot itself
become hidden-state truth, relationship movement, exclusivity, partner choice,
consent, or R/S evidence.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable

from services.ingest.msc_source_tier import require_no_attention_allocation_prior


SCHEMA = "MSC-DYADIC-ATTENTION-PRIORITY-CANDIDATE-1.0"
ERROR = "MSC-RC-DYADIC-ATTENTION-PRIORITY-001"
AUTHORITY_LAW = "AUTH-014"
CONTEXT_KEY_PREFIX = "dyadic_attention_priority."
MIN_COMPETING_CHANNELS = 2


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DyadicAttentionPriorityCandidateEngine:
    """Persist an experimental Tier-2 candidate without promoting its meaning."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS dyadic_attention_priority_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    candidate_key TEXT NOT NULL,
                    context_key TEXT NOT NULL,
                    context_ids_json TEXT NOT NULL,
                    evidence_count INTEGER NOT NULL,
                    competing_channel_max INTEGER NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    evidence_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_dyadic_attention_priority
                    ON dyadic_attention_priority_evaluations(
                        relation_id,candidate_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-161",
            "source_contract_class": "EXPERIMENTAL/CANDIDATE",
            "source_artifact": "Daily Growth Tracker 2026-09-13",
            "work_type": "ANALYTICS",
            "owner": "Context/Manual/AttentionAllocationModel",
            "authority_laws": [AUTHORITY_LAW],
            "candidate_name": (
                "Dyadic Attention Priority / Interaction-Priority Allocation"
            ),
            "validated_multi_chat_evidence_required": True,
            "minimum_competing_channels": MIN_COMPETING_CHANNELS,
            "single_channel_activity_can_define_candidate": False,
            "raw_message_inference_allowed": False,
            "candidate_remains_tier2_context": True,
            "candidate_is_current_hidden_state_fact": False,
            "direct_timing_exposure_corroboration_required_for_promotion": True,
            "promotion_out_of_candidate_defined_here": False,
            "candidate_can_independently_raise_r_or_s": False,
            "candidate_can_prove_romance": False,
            "candidate_can_prove_exclusivity": False,
            "candidate_can_prove_partner_choice": False,
            "candidate_can_prove_consent": False,
            "downstream_presentation_can_redefine_result": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "evaluation_mutates_current_hidden_state": False,
            "selected_multi_chat_evidence_frozen_in_receipt": True,
            "later_multi_chat_evidence_invalidates_prior_receipt": False,
        }

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _normalize_candidate_key(cls, value: Any) -> str:
        candidate_key = cls._clean(value, 120)
        if not candidate_key:
            raise ValueError(ERROR + ": candidate_key is required")
        if any(ch.isspace() for ch in candidate_key):
            raise ValueError(ERROR + ": candidate_key cannot contain whitespace")
        return candidate_key

    @classmethod
    def _context_key(cls, candidate_key: str) -> str:
        return CONTEXT_KEY_PREFIX + candidate_key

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
        candidate_key: str,
    ) -> dict[str, Any] | None:
        item = dict(row)
        try:
            value = json.loads(item["value_json"])
        except (TypeError, ValueError, KeyError) as exc:
            raise ValueError(
                ERROR + ": multi-chat evidence contains invalid value_json"
            ) from exc
        if not isinstance(value, dict):
            return None
        if str(item.get("source_tier") or "").strip().lower() != "tier2":
            return None
        if value.get("validated_multi_chat_evidence") is not True:
            return None
        if cls._clean(value.get("candidate_key"), 120) != candidate_key:
            return None
        if "allocation_observation" not in value:
            return None
        try:
            competing_channels = int(value.get("competing_channel_count", 0))
        except (TypeError, ValueError) as exc:
            raise ValueError(
                ERROR + ": competing_channel_count must be an integer"
            ) from exc
        if competing_channels < MIN_COMPETING_CHANNELS:
            return None
        return {
            "context_id": item["context_id"],
            "relation_id": item["relation_id"],
            "context_key": item["context_key"],
            "candidate_key": candidate_key,
            "allocation_observation": value.get("allocation_observation"),
            "competing_channel_count": competing_channels,
            "validation_basis": value.get("validation_basis"),
            "source_contract": value.get("source_contract"),
            "value": value,
            "source_tier": item["source_tier"],
            "confidence": item["confidence"],
            "source_kind": item["source_kind"],
            "source_ref": item["source_ref"],
            "status": item["status"],
            "created_at": item["created_at"],
            "updated_at": item["updated_at"],
        }

    def _load_evidence(
        self,
        *,
        relation_id: str,
        candidate_key: str,
        context_ids: list[str] | None,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        context_key = self._context_key(candidate_key)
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
            evidence = self._manifest_item(
                row,
                candidate_key=candidate_key,
            )
            if evidence is not None:
                manifested.append(evidence)
                by_id[str(evidence["context_id"])] = evidence

        if context_ids is not None:
            missing = [item for item in context_ids if item not in by_id]
            if missing:
                raise ValueError(
                    ERROR
                    + ": selected context record is missing, inactive, "
                    + "non-tier2, unvalidated, lacks competing channels, "
                    + "or belongs to another relation/candidate key: "
                    + ",".join(missing)
                )
            manifested = [by_id[item] for item in context_ids]
        return manifested

    @staticmethod
    def _result(evidence_count: int) -> tuple[str, str]:
        if evidence_count == 0:
            return (
                "UNKNOWN_NO_VALIDATED_MULTI_CHAT_EVIDENCE",
                "UNKNOWN_NO_DATA",
            )
        return (
            "TIER2_DYADIC_ATTENTION_PRIORITY_CANDIDATE_CONTEXT",
            "EXPERIMENTAL_CANDIDATE_UNPROMOTED",
        )

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        candidate_key: str,
        context_key: str,
        context_ids: list[str],
        evidence_count: int,
        competing_channel_max: int,
        result_state: str,
        status: str,
        evidence_manifest: list[dict[str, Any]],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "candidate_key": candidate_key,
            "context_key": context_key,
            "context_ids": context_ids,
            "evidence_count": evidence_count,
            "competing_channel_max": competing_channel_max,
            "result_state": result_state,
            "status": status,
            "evidence_manifest": evidence_manifest,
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
        item["evidence_manifest"] = json.loads(
            item.pop("evidence_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Context/Manual/AttentionAllocationModel"
        item["candidate_context"] = [
            {
                "context_id": evidence.get("context_id"),
                "allocation_observation": evidence.get(
                    "allocation_observation"
                ),
                "competing_channel_count": evidence.get(
                    "competing_channel_count"
                ),
                "source_tier": evidence.get("source_tier"),
                "source_ref": evidence.get("source_ref"),
            }
            for evidence in item["evidence_manifest"]
            if isinstance(evidence, dict)
        ]
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        candidate_key: str,
        context_ids: Iterable[Any] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        candidate_key = self._normalize_candidate_key(candidate_key)
        require_no_attention_allocation_prior(candidate_key)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        selected_ids = self._normalize_context_ids(context_ids)
        context_key = self._context_key(candidate_key)
        manifest = self._load_evidence(
            relation_id=relation_id,
            candidate_key=candidate_key,
            context_ids=selected_ids,
        )
        for item in manifest:
            require_no_attention_allocation_prior(provenance=item)
        ids = [str(item["context_id"]) for item in manifest]
        evidence_count = len(manifest)
        competing_channel_max = max(
            (
                int(item["competing_channel_count"])
                for item in manifest
            ),
            default=0,
        )
        result_state, status = self._result(evidence_count)

        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            candidate_key=candidate_key,
            context_key=context_key,
            context_ids=ids,
            evidence_count=evidence_count,
            competing_channel_max=competing_channel_max,
            result_state=result_state,
            status=status,
            evidence_manifest=manifest,
        )
        fingerprint = self._fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM dyadic_attention_priority_evaluations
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

        evaluation_id = "rel-dyadic-attention-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO dyadic_attention_priority_evaluations(
                    evaluation_id,relation_id,candidate_key,context_key,
                    context_ids_json,evidence_count,competing_channel_max,
                    result_state,status,evidence_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    candidate_key,
                    context_key,
                    _json(ids),
                    evidence_count,
                    competing_channel_max,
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
                SELECT * FROM dyadic_attention_priority_evaluations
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
        candidate_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        params: list[Any] = [relation_id]
        where = "relation_id=?"
        if candidate_key:
            where += " AND candidate_key=?"
            params.append(self._normalize_candidate_key(candidate_key))
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM dyadic_attention_priority_evaluations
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
                SELECT * FROM dyadic_attention_priority_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        manifest = item["evidence_manifest"]
        ids = item["context_ids"]
        if not isinstance(manifest, list):
            errors.append("evidence_manifest_not_array")
            manifest = []
        if not isinstance(ids, list):
            errors.append("context_ids_not_array")
            ids = []
        manifest_ids = [
            str(evidence.get("context_id") or "")
            for evidence in manifest
            if isinstance(evidence, dict)
        ]
        if ids != manifest_ids:
            errors.append("context_ids_manifest_mismatch")
        if int(item["evidence_count"]) != len(manifest):
            errors.append("evidence_count_mismatch")

        computed_channel_max = 0
        for evidence in manifest:
            if not isinstance(evidence, dict):
                errors.append("multi_chat_evidence_item_not_object")
                continue
            value = evidence.get("value")
            try:
                channels = int(evidence.get("competing_channel_count", 0))
            except (TypeError, ValueError):
                channels = 0
                errors.append("invalid_competing_channel_count")
            computed_channel_max = max(computed_channel_max, channels)
            if (
                not isinstance(value, dict)
                or evidence.get("source_tier") != "tier2"
                or value.get("validated_multi_chat_evidence") is not True
                or self._clean(value.get("candidate_key"), 120)
                != item["candidate_key"]
                or "allocation_observation" not in value
                or channels < MIN_COMPETING_CHANNELS
            ):
                errors.append("invalid_validated_multi_chat_evidence_item")
        if int(item["competing_channel_max"]) != computed_channel_max:
            errors.append("competing_channel_max_mismatch")

        expected_result, expected_status = self._result(len(manifest))
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        expected_context_key = self._context_key(item["candidate_key"])
        if item["context_key"] != expected_context_key:
            errors.append("context_key_mismatch")

        expected_source_hash = self._source_hash(
            relation_id=item["relation_id"],
            candidate_key=item["candidate_key"],
            context_key=item["context_key"],
            context_ids=ids,
            evidence_count=int(item["evidence_count"]),
            competing_channel_max=int(item["competing_channel_max"]),
            result_state=item["result_state"],
            status=item["status"],
            evidence_manifest=manifest,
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
