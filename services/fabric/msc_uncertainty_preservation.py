"""CAP-186 source-bounded uncertainty-preservation policy.

Recovered contract:
- Ambiguity is not converted into manufactured hope or hopelessness.
- Missing, partial, censored, unsampled, or otherwise incomplete coverage is
  not negative evidence by default.
- Thor internal hope/fear/anxiety cannot move counterpart-side state.
- A directional interpretation requires source packets explicitly scoped to
  the target and adequate coverage; context-only packets remain context.

This module lives in Decision / Candidate Selection because CAP-186 is an
interpretation-policy guard, not a relationship-state authority.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any

from services.storage.msc_sqlite import durable_connect


SCHEMA = "MSC-UNCERTAINTY-PRESERVATION-1.0"
ERROR = "MSC-UNCERTAINTY-PRESERVATION-001"

VALID_TARGET_SCOPES = {
    "COUNTERPART_STATE",
    "RELATIONSHIP_STATE",
    "DECISION_CANDIDATE",
    "GENERAL_INTERPRETATION",
}
VALID_EVIDENCE_SCOPES = {
    "TARGET",
    "THOR_STATE",
    "CONTEXT",
    "UNKNOWN",
}
VALID_DIRECTIONS = {
    "POSITIVE",
    "NEGATIVE",
    "NEUTRAL",
    "AMBIGUOUS",
    "CONFLICTING",
}
VALID_COVERAGE_STATES = {
    "COMPLETE",
    "PARTIAL",
    "CENSORED",
    "UNSAMPLED",
    "UNKNOWN",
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


class UncertaintyPreservationStore:
    """Persist interpretation-policy receipts without mutating source state."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path, timeout=10.0)

    def _init_schema(self) -> None:
        with self._lock, self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS uncertainty_preservation_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    subject_key TEXT NOT NULL,
                    target_scope TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_count INTEGER NOT NULL,
                    target_evidence_count INTEGER NOT NULL,
                    contextual_source_count INTEGER NOT NULL,
                    thor_state_source_count INTEGER NOT NULL,
                    ambiguity_count INTEGER NOT NULL,
                    conflict_count INTEGER NOT NULL,
                    coverage_state TEXT NOT NULL,
                    source_packets_json TEXT NOT NULL,
                    coverage_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_uncertainty_preservation_subject
                    ON uncertainty_preservation_evaluations(
                        subject_key,target_scope,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _source_packet(cls, raw: Any, index: int) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + f": source_packets[{index}] must be an object")
        source_id = cls._clean(raw.get("source_id"), 300)
        evidence_scope = cls._clean(raw.get("evidence_scope"), 60).upper()
        direction = cls._clean(raw.get("direction"), 40).upper()
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        observed_at = cls._clean(raw.get("observed_at"), 120)

        if not all(
            (source_id, evidence_scope, direction, source_ref, source_tier, observed_at)
        ):
            raise ValueError(
                ERROR
                + f": source_packets[{index}] identity/scope/direction/provenance required"
            )
        if evidence_scope not in VALID_EVIDENCE_SCOPES:
            raise ValueError(
                ERROR + f": source_packets[{index}] evidence_scope unsupported"
            )
        if direction not in VALID_DIRECTIONS:
            raise ValueError(
                ERROR + f": source_packets[{index}] direction unsupported"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(
                ERROR + f": source_packets[{index}] source_tier unsupported"
            )
        return {
            "source_id": source_id,
            "evidence_scope": evidence_scope,
            "direction": direction,
            "claim_summary": (
                cls._clean(raw.get("claim_summary"), 4000) or None
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "observed_at": observed_at,
        }

    @classmethod
    def _source_packets(cls, raw: Any) -> list[dict[str, Any]]:
        if raw is None:
            raw = []
        if not isinstance(raw, list):
            raise ValueError(ERROR + ": source_packets must be a list")
        by_id: dict[str, dict[str, Any]] = {}
        for index, value in enumerate(raw):
            item = cls._source_packet(value, index)
            prior = by_id.get(item["source_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(ERROR + ": conflicting duplicate source_id")
                continue
            by_id[item["source_id"]] = item
        return sorted(
            by_id.values(),
            key=lambda item: (item["observed_at"], item["source_id"]),
        )

    @classmethod
    def _coverage(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": coverage must be an object")
        available = raw.get("source_available")
        if not isinstance(available, bool):
            raise ValueError(ERROR + ": coverage.source_available must be boolean")
        state = cls._clean(raw.get("coverage_state"), 40).upper()
        if state not in VALID_COVERAGE_STATES:
            raise ValueError(ERROR + ": coverage.coverage_state unsupported")
        source_ref = cls._clean(raw.get("source_ref"), 2000) or None
        source_horizon = cls._clean(raw.get("source_horizon"), 300) or None
        gaps = raw.get("known_gaps") or []
        if not isinstance(gaps, list):
            raise ValueError(ERROR + ": coverage.known_gaps must be a list")
        gaps = [cls._clean(value, 1000) for value in gaps if cls._clean(value, 1000)]
        if available and (not source_ref or not source_horizon):
            raise ValueError(
                ERROR + ": available coverage requires source_ref/source_horizon"
            )
        if state == "COMPLETE" and not available:
            raise ValueError(
                ERROR + ": COMPLETE coverage cannot have source_available=false"
            )
        return {
            "source_available": available,
            "coverage_state": state,
            "known_gaps": gaps,
            "source_ref": source_ref,
            "source_horizon": source_horizon,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-186",
            "audit_unit": "LT-AUDIT-MIG-186",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT/IMPLICIT",
            "source_evidence": [
                "C09",
                "C14",
                "CO-037",
                "PAT-061",
                "AUTH-015",
                "AUTH-027",
                "AUTH-038",
            ],
            "work_type": "ANALYTICS",
            "owner": "Decision Engine/Interpretation Policy",
            "foundation_transactions": [12],
            "reads": ["source", "coverage"],
            "ambiguity_becomes_positive": False,
            "ambiguity_becomes_negative": False,
            "missing_becomes_negative": False,
            "partial_coverage_becomes_negative": False,
            "censored_becomes_negative": False,
            "unsampled_becomes_negative": False,
            "thor_state_moves_counterpart_state": False,
            "context_is_target_evidence": False,
            "target_scoped_evidence_required_for_direction": True,
            "source_horizon_preserved": True,
            "manufactured_hope_allowed": False,
            "manufactured_hopelessness_allowed": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "automatic_behavior_executed": False,
        }

    @classmethod
    def _result(
        cls,
        *,
        target_scope: str,
        packets: list[dict[str, Any]],
        coverage: dict[str, Any],
    ) -> dict[str, Any]:
        target_packets = [
            item for item in packets if item["evidence_scope"] == "TARGET"
        ]
        contextual = [
            item for item in packets if item["evidence_scope"] == "CONTEXT"
        ]
        thor_state = [
            item for item in packets if item["evidence_scope"] == "THOR_STATE"
        ]
        ambiguous = [
            item for item in target_packets if item["direction"] == "AMBIGUOUS"
        ]
        conflicting = [
            item for item in target_packets if item["direction"] == "CONFLICTING"
        ]
        positive = [
            item for item in target_packets if item["direction"] == "POSITIVE"
        ]
        negative = [
            item for item in target_packets if item["direction"] == "NEGATIVE"
        ]

        if not coverage["source_available"]:
            result_state = "UNCERTAINTY_PRESERVED_NO_SOURCE"
            status = "UNKNOWN_NO_DATA"
            directional_support = "UNKNOWN"
        elif coverage["coverage_state"] != "COMPLETE":
            result_state = "UNCERTAINTY_PRESERVED_INCOMPLETE_COVERAGE"
            status = "UNCERTAINTY_PRESERVED"
            directional_support = "UNKNOWN"
        elif not packets:
            result_state = "UNCERTAINTY_PRESERVED_NO_SOURCE_PACKETS"
            status = "UNKNOWN_NO_DATA"
            directional_support = "UNKNOWN"
        elif ambiguous:
            result_state = "UNCERTAINTY_PRESERVED_AMBIGUOUS_EVIDENCE"
            status = "UNCERTAINTY_PRESERVED"
            directional_support = "UNKNOWN"
        elif conflicting or (positive and negative):
            result_state = "UNCERTAINTY_PRESERVED_CONFLICTING_EVIDENCE"
            status = "CONTRADICTION_PRESERVED"
            directional_support = "UNKNOWN"
        elif not target_packets:
            result_state = "UNCERTAINTY_PRESERVED_SCOPE_MISMATCH"
            status = "UNCERTAINTY_PRESERVED"
            directional_support = "UNKNOWN"
        elif positive:
            result_state = "TARGET_SCOPED_POSITIVE_SUPPORT"
            status = "DIRECTIONALLY_SUPPORTED"
            directional_support = "POSITIVE"
        elif negative:
            result_state = "TARGET_SCOPED_NEGATIVE_SUPPORT"
            status = "DIRECTIONALLY_SUPPORTED"
            directional_support = "NEGATIVE"
        else:
            result_state = "UNCERTAINTY_PRESERVED_NO_DIRECTIONAL_SUPPORT"
            status = "UNCERTAINTY_PRESERVED"
            directional_support = "UNKNOWN"

        uncertainty_preserved = directional_support == "UNKNOWN"
        return {
            "result_state": result_state,
            "status": status,
            "target_scope": target_scope,
            "directional_support": directional_support,
            "uncertainty_preserved": uncertainty_preserved,
            "source_count": len(packets),
            "target_evidence_count": len(target_packets),
            "contextual_source_count": len(contextual),
            "thor_state_source_count": len(thor_state),
            "ambiguity_count": len(ambiguous),
            "conflict_count": len(conflicting) + int(bool(positive and negative)),
            "coverage_state": coverage["coverage_state"],
            "known_gaps": list(coverage["known_gaps"]),
            "manufactured_hope": False,
            "manufactured_hopelessness": False,
            "missing_treated_as_negative": False,
            "thor_state_promoted_to_counterpart_evidence": False,
            "context_promoted_to_target_evidence": False,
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
        item["source_packets"] = json.loads(item.pop("source_packets_json"))
        item["coverage"] = json.loads(item.pop("coverage_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Decision Engine/Interpretation Policy"
        return item

    def evaluate(
        self,
        *,
        subject_key: str,
        target_scope: str,
        state_horizon: str,
        source_packets: list[dict[str, Any]],
        coverage: dict[str, Any],
        note: str = "",
    ) -> dict[str, Any]:
        subject_key = self._clean(subject_key, 300)
        target_scope = self._clean(target_scope, 60).upper()
        state_horizon = self._clean(state_horizon, 300)
        if not subject_key or not state_horizon:
            raise ValueError(
                ERROR + ": subject_key and state_horizon are required"
            )
        if target_scope not in VALID_TARGET_SCOPES:
            raise ValueError(ERROR + ": target_scope unsupported")

        packets = self._source_packets(source_packets)
        coverage_state = self._coverage(coverage)
        result = self._result(
            target_scope=target_scope,
            packets=packets,
            coverage=coverage_state,
        )
        metadata = self._metadata()
        source_manifest = {
            "subject_key": subject_key,
            "target_scope": target_scope,
            "state_horizon": state_horizon,
            "source_packets": packets,
            "coverage": coverage_state,
            "source_contract": {
                "capability": "CAP-186",
                "ambiguity_is_not_hope_or_hopelessness": True,
                "missing_or_incomplete_is_not_negative_by_default": True,
                "thor_internal_state_cannot_move_counterpart_state": True,
                "target_scoped_evidence_required_for_direction": True,
                "source_horizon_must_remain_visible": True,
                "downstream_presentation_may_redefine": False,
            },
        }
        source_hash = _sha(
            {"source_manifest": source_manifest, "result": result}
        )
        fingerprint = _sha(
            {"source_manifest": source_manifest, "metadata": metadata}
        )

        with self._lock, self._connect() as con:
            row = con.execute(
                """
                SELECT * FROM uncertainty_preservation_evaluations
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

        evaluation_id = "uncertainty-preservation-" + uuid.uuid4().hex
        with self._lock, self._connect() as con:
            con.execute(
                """
                INSERT INTO uncertainty_preservation_evaluations(
                    evaluation_id,subject_key,target_scope,state_horizon,
                    result_state,status,source_count,target_evidence_count,
                    contextual_source_count,thor_state_source_count,
                    ambiguity_count,conflict_count,coverage_state,
                    source_packets_json,coverage_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    subject_key,
                    target_scope,
                    state_horizon,
                    result["result_state"],
                    result["status"],
                    result["source_count"],
                    result["target_evidence_count"],
                    result["contextual_source_count"],
                    result["thor_state_source_count"],
                    result["ambiguity_count"],
                    result["conflict_count"],
                    result["coverage_state"],
                    _json(packets),
                    _json(coverage_state),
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
                SELECT * FROM uncertainty_preservation_evaluations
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
        with self._lock, self._connect() as con:
            row = con.execute(
                """
                SELECT * FROM uncertainty_preservation_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        expected = self._result(
            target_scope=item["target_scope"],
            packets=item["source_packets"],
            coverage=item["coverage"],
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
        for key in ("subject_key", "target_scope", "state_horizon"):
            if manifest.get(key) != item.get(key):
                errors.append("SOURCE_MANIFEST_ROW_MISMATCH:" + key)
        if manifest.get("source_packets") != item["source_packets"]:
            errors.append("SOURCE_MANIFEST_ROW_MISMATCH:source_packets")
        if manifest.get("coverage") != item["coverage"]:
            errors.append("SOURCE_MANIFEST_ROW_MISMATCH:coverage")
        if expected != item["result"]:
            errors.append("RESULT_MISMATCH")
        count_fields = (
            "source_count",
            "target_evidence_count",
            "contextual_source_count",
            "thor_state_source_count",
            "ambiguity_count",
            "conflict_count",
        )
        for key in count_fields:
            if item[key] != expected[key]:
                errors.append(key.upper() + "_MISMATCH")
        if item["coverage_state"] != expected["coverage_state"]:
            errors.append("COVERAGE_STATE_MISMATCH")
        if item["result_state"] != expected["result_state"]:
            errors.append("RESULT_STATE_MISMATCH")
        if item["status"] != expected["status"]:
            errors.append("STATUS_MISMATCH")
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("SOURCE_MANIFEST_HASH_MISMATCH")
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("FINGERPRINT_MISMATCH")
        if item["metadata"] != self._metadata():
            errors.append("METADATA_MISMATCH")
        if item["result"].get("manufactured_hope") is not False:
            errors.append("MANUFACTURED_HOPE_FIREWALL")
        if item["result"].get("manufactured_hopelessness") is not False:
            errors.append("MANUFACTURED_HOPELESSNESS_FIREWALL")
        if (
            item["result"].get("thor_state_promoted_to_counterpart_evidence")
            is not False
        ):
            errors.append("THOR_TO_COUNTERPART_FIREWALL")
        if item["result"].get("relationship_state_mutated") is not False:
            errors.append("RELATIONSHIP_STATE_FIREWALL")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "evaluation_id": evaluation_id,
            "errors": errors,
        }

    def list_evaluations(
        self,
        *,
        subject_key: str | None = None,
        target_scope: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(1000, int(limit)))
        clauses: list[str] = []
        params: list[Any] = []
        if subject_key is not None:
            key = self._clean(subject_key, 300)
            if not key:
                raise ValueError(ERROR + ": subject_key is empty")
            clauses.append("subject_key=?")
            params.append(key)
        if target_scope is not None:
            scope = self._clean(target_scope, 60).upper()
            if scope not in VALID_TARGET_SCOPES:
                raise ValueError(ERROR + ": target_scope unsupported")
            clauses.append("target_scope=?")
            params.append(scope)
        query = "SELECT * FROM uncertainty_preservation_evaluations"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self._lock, self._connect() as con:
            rows = con.execute(query, params).fetchall()
        return [self._item(row) for row in rows]

    def latest_evaluation(
        self,
        *,
        subject_key: str | None = None,
        target_scope: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_evaluations(
            subject_key=subject_key,
            target_scope=target_scope,
            limit=1,
        )
        return items[0] if items else None
