"""Implementation-reliability tracking for Learning Thor reconciliation.

CAP-140 / CO-032 / SP3-006: promises or plans are linked to later
follow-through as a distinct longitudinal reliability signal. AUTH-014 keeps
that signal in Context/Manual authority: it is context, not a current hidden-
state fact and not relationship, selection, enactment, consent, or calibration
authority.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-IMPLEMENTATION-RELIABILITY-1.0"
ERROR = "MSC-RC-IMPLEMENTATION-RELIABILITY-001"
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


class ImplementationReliabilityEngine:
    """Persist source-bounded promise/follow-through reliability receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS implementation_reliability_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    promise_branch_id TEXT NOT NULL,
                    follow_through_branch_id TEXT,
                    linked_branch_key TEXT NOT NULL,
                    promise_branch_json TEXT NOT NULL,
                    follow_through_branch_json TEXT,
                    reliability_evidence_eligible INTEGER NOT NULL,
                    reliability_signal_kind TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_implementation_reliability
                    ON implementation_reliability_evaluations(
                        relation_id,horizon_kind,created_at DESC
                    );
                """
            )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-140",
            "source_contract_class": "REPEATED-BEHAVIOR",
            "source_cluster": "C04 Sept24/25",
            "source_rules": ["CO-032", "SP3-006"],
            "work_type": "STATE MODEL",
            "owner": "Context/Manual/ReliabilityModel",
            "authority_laws": [AUTHORITY_LAW],
            "promise_and_later_follow_through_linked": True,
            "linked_follow_through_is_distinct_reliability_signal": True,
            "missing_follow_through_is_negative_reliability_evidence": False,
            "unlinked_follow_through_is_reliability_evidence": False,
            "same_or_earlier_follow_through_is_reliability_evidence": False,
            "reliability_signal_remains_context": True,
            "reliability_signal_is_current_hidden_state_fact": False,
            "reliability_signal_is_relationship_state": False,
            "reliability_signal_is_formal_selection": False,
            "reliability_signal_is_enactment": False,
            "reliability_signal_is_consent": False,
            "historical_signal_can_self_promote_current": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_context_records": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_behavioral_selection": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_calibration": False,
            "evaluation_mutates_current_hidden_state": False,
            "selected_source_branches_frozen_in_receipt": True,
            "later_follow_through_creates_new_receipt": True,
        }

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _normalize_horizon(cls, value: Any) -> str:
        horizon = cls._clean(value, 32).upper()
        if horizon not in {"CURRENT", "HISTORICAL"}:
            raise ValueError(ERROR + ": horizon_kind must be CURRENT or HISTORICAL")
        return horizon

    @staticmethod
    def _explicit_bool(value: Any, field: str) -> tuple[bool, Any]:
        if isinstance(value, bool):
            return value, value
        if isinstance(value, int) and value in {0, 1}:
            return bool(value), value
        if isinstance(value, str):
            normalized = value.strip().upper()
            if normalized in {"YES", "TRUE", "OBSERVED", "PRESENT", "CONFIRMED", "1"}:
                return True, value
            if normalized in {"NO", "FALSE", "NOT_OBSERVED", "ABSENT", "UNCONFIRMED", "0"}:
                return False, value
        raise ValueError(ERROR + f": {field} requires an explicit boolean-like value")

    @staticmethod
    def _parse_time(value: str, field: str) -> datetime:
        text = str(value or "").strip()
        if not text:
            raise ValueError(ERROR + f": {field} is required")
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(ERROR + f": {field} must be ISO-8601") from exc
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    @classmethod
    def _normalize_promise_branch(cls, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": promise_branch must be an object")
        branch_id = cls._clean(value.get("branch_id"), 300)
        link_key = cls._clean(value.get("link_key"), 300)
        source_ref = cls._clean(value.get("source_ref"), 1000)
        source_tier = cls._clean(value.get("source_tier"), 100)
        source_identity = cls._clean(value.get("source_identity"), 500)
        observed_at = cls._clean(value.get("observed_at"), 100)
        if not all(
            [branch_id, link_key, source_ref, source_tier, source_identity, observed_at]
        ):
            raise ValueError(
                ERROR
                + ": promise_branch requires branch_id, link_key, source_ref, "
                + "source_tier, source_identity, and observed_at"
            )
        cls._parse_time(observed_at, "promise_branch.observed_at")
        promise, source_native = cls._explicit_bool(
            value.get("promise_or_plan"),
            "promise_branch.promise_or_plan",
        )
        return {
            "branch_id": branch_id,
            "link_key": link_key,
            "promise_or_plan": promise,
            "promise_or_plan_source_native": source_native,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "observed_at": observed_at,
        }

    @classmethod
    def _normalize_follow_through_branch(
        cls,
        value: Any,
    ) -> dict[str, Any] | None:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": follow_through_branch must be an object or null")
        branch_id = cls._clean(value.get("branch_id"), 300)
        link_key = cls._clean(value.get("link_key"), 300)
        source_ref = cls._clean(value.get("source_ref"), 1000)
        source_tier = cls._clean(value.get("source_tier"), 100)
        source_identity = cls._clean(value.get("source_identity"), 500)
        observed_at = cls._clean(value.get("observed_at"), 100)
        if not all(
            [branch_id, link_key, source_ref, source_tier, source_identity, observed_at]
        ):
            raise ValueError(
                ERROR
                + ": follow_through_branch requires branch_id, link_key, source_ref, "
                + "source_tier, source_identity, and observed_at"
            )
        cls._parse_time(observed_at, "follow_through_branch.observed_at")
        observed, source_native = cls._explicit_bool(
            value.get("follow_through_observed"),
            "follow_through_branch.follow_through_observed",
        )
        return {
            "branch_id": branch_id,
            "link_key": link_key,
            "follow_through_observed": observed,
            "follow_through_observed_source_native": source_native,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "observed_at": observed_at,
        }

    @classmethod
    def _classify(
        cls,
        promise: dict[str, Any],
        follow_through: dict[str, Any] | None,
    ) -> tuple[bool, str, str, str]:
        if not promise["promise_or_plan"]:
            return (
                False,
                "NO_RELIABILITY_SIGNAL",
                "NOT_PROMISE_OR_PLAN_NO_RELIABILITY_EVIDENCE",
                "STATE_RESOLVED",
            )
        if follow_through is None:
            return (
                False,
                "PENDING",
                "PROMISE_PENDING_FOLLOW_THROUGH",
                "UNRESOLVED_PENDING",
            )
        if follow_through["link_key"] != promise["link_key"]:
            return (
                False,
                "NO_RELIABILITY_SIGNAL",
                "UNLINKED_BRANCH_NO_RELIABILITY_EVIDENCE",
                "STATE_RESOLVED",
            )
        if not follow_through["follow_through_observed"]:
            return (
                False,
                "NO_RELIABILITY_SIGNAL",
                "LINKED_FOLLOW_THROUGH_NOT_OBSERVED",
                "STATE_RESOLVED",
            )
        promise_time = cls._parse_time(
            promise["observed_at"],
            "promise_branch.observed_at",
        )
        follow_time = cls._parse_time(
            follow_through["observed_at"],
            "follow_through_branch.observed_at",
        )
        if follow_time <= promise_time:
            raise ValueError(
                ERROR
                + ": observed follow-through must be later than the promise/plan branch"
            )
        return (
            True,
            "POSITIVE_FOLLOW_THROUGH",
            "LINKED_FOLLOW_THROUGH_RELIABILITY_EVIDENCE",
            "STATE_RESOLVED",
        )

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        horizon_kind: str,
        promise_branch: dict[str, Any],
        follow_through_branch: dict[str, Any] | None,
        reliability_evidence_eligible: bool,
        reliability_signal_kind: str,
        result_state: str,
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "horizon_kind": horizon_kind,
            "promise_branch": promise_branch,
            "follow_through_branch": follow_through_branch,
            "reliability_evidence_eligible": reliability_evidence_eligible,
            "reliability_signal_kind": reliability_signal_kind,
            "result_state": result_state,
            "status": status,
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
        item["promise_branch"] = json.loads(item.pop("promise_branch_json"))
        raw_follow = item.pop("follow_through_branch_json")
        item["follow_through_branch"] = (
            json.loads(raw_follow) if raw_follow is not None else None
        )
        item["reliability_evidence_eligible"] = bool(
            item["reliability_evidence_eligible"]
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Context/Manual/ReliabilityModel"
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        horizon_kind: str,
        promise_branch: Any,
        follow_through_branch: Any = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        horizon = self._normalize_horizon(horizon_kind)
        promise = self._normalize_promise_branch(promise_branch)
        follow = self._normalize_follow_through_branch(follow_through_branch)
        (
            eligible,
            signal_kind,
            result_state,
            status,
        ) = self._classify(promise, follow)
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            horizon_kind=horizon,
            promise_branch=promise,
            follow_through_branch=follow,
            reliability_evidence_eligible=eligible,
            reliability_signal_kind=signal_kind,
            result_state=result_state,
            status=status,
        )
        fingerprint = self._fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM implementation_reliability_evaluations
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

        evaluation_id = "rel-implementation-reliability-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO implementation_reliability_evaluations(
                    evaluation_id,relation_id,horizon_kind,promise_branch_id,
                    follow_through_branch_id,linked_branch_key,promise_branch_json,
                    follow_through_branch_json,reliability_evidence_eligible,
                    reliability_signal_kind,result_state,status,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    horizon,
                    promise["branch_id"],
                    follow["branch_id"] if follow is not None else None,
                    promise["link_key"],
                    _json(promise),
                    _json(follow) if follow is not None else None,
                    int(eligible),
                    signal_kind,
                    result_state,
                    status,
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    _now(),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM implementation_reliability_evaluations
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
        horizon_kind: str | None = None,
        link_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        params: list[Any] = [relation_id]
        where = "relation_id=?"
        if horizon_kind:
            where += " AND horizon_kind=?"
            params.append(self._normalize_horizon(horizon_kind))
        if link_key:
            where += " AND linked_branch_key=?"
            params.append(self._clean(link_key, 300))
        params.append(max(1, min(int(limit), 1000)))
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM implementation_reliability_evaluations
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
                SELECT * FROM implementation_reliability_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        promise = item["promise_branch"]
        follow = item["follow_through_branch"]

        if item["promise_branch_id"] != promise.get("branch_id"):
            errors.append("promise_branch_id_mismatch")
        expected_follow_id = follow.get("branch_id") if follow is not None else None
        if item["follow_through_branch_id"] != expected_follow_id:
            errors.append("follow_through_branch_id_mismatch")
        if item["linked_branch_key"] != promise.get("link_key"):
            errors.append("linked_branch_key_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        try:
            (
                expected_eligible,
                expected_signal,
                expected_result,
                expected_status,
            ) = self._classify(promise, follow)
        except ValueError:
            errors.append("source_branch_temporal_order_invalid")
            expected_eligible = item["reliability_evidence_eligible"]
            expected_signal = item["reliability_signal_kind"]
            expected_result = item["result_state"]
            expected_status = item["status"]

        if item["reliability_evidence_eligible"] != expected_eligible:
            errors.append("reliability_evidence_eligible_mismatch")
        if item["reliability_signal_kind"] != expected_signal:
            errors.append("reliability_signal_kind_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            horizon_kind=item["horizon_kind"],
            promise_branch=promise,
            follow_through_branch=follow,
            reliability_evidence_eligible=item["reliability_evidence_eligible"],
            reliability_signal_kind=item["reliability_signal_kind"],
            result_state=item["result_state"],
            status=item["status"],
        )
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            source_manifest_sha256=expected_hash,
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
