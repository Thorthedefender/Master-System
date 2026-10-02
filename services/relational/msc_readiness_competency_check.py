"""CAP-251 readiness gates as competency checks.

Recovered source contract:
- Readiness gates assess competency/readiness; they are not blanket
  prohibitions.
- A failed or partial readiness check routes to skill/regulation work.
- Failure does not imply permanent inability or disallowance.
- Missing source stays UNKNOWN/NO_DATA and contradictions are preserved.
- Readiness is Thor-side state only and cannot move counterpart/relationship
  state, consent, calibration, or independent safety/relationship gates.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-READINESS-COMPETENCY-CHECK-1.0"
ERROR = "MSC-READINESS-COMPETENCY-001"

VALID_ASSESSMENTS = {"PASS", "PARTIAL", "FAIL", "UNKNOWN"}
VALID_CHECK_KINDS = {"COMPETENCY", "SAFETY"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3", "derived"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


class ReadinessCompetencyCheckEngine:
    """Persist source-bounded Thor-side readiness competency receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS readiness_competency_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    readiness_id TEXT NOT NULL,
                    readiness_name TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    readiness_state TEXT NOT NULL,
                    live_check_count INTEGER NOT NULL,
                    historical_check_count INTEGER NOT NULL,
                    pass_count INTEGER NOT NULL,
                    partial_count INTEGER NOT NULL,
                    fail_count INTEGER NOT NULL,
                    unknown_count INTEGER NOT NULL,
                    contradiction_count INTEGER NOT NULL,
                    checks_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_readiness_competency_scope
                    ON readiness_competency_evaluations(
                        relation_id,readiness_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _normalize_check(
        cls,
        raw: Any,
        index: int,
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                ERROR + f": readiness check {index} must be an object"
            )
        check_id = cls._clean(raw.get("check_id"), 300)
        competency_id = cls._clean(raw.get("competency_id"), 300)
        competency_name = cls._clean(raw.get("competency_name"), 600)
        assessment = cls._clean(
            raw.get("assessment"),
            40,
        ).upper()
        check_kind = cls._clean(
            raw.get("check_kind") or "COMPETENCY",
            40,
        ).upper()
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)

        if not all(
            (
                check_id,
                competency_id,
                competency_name,
                assessment,
                source_ref,
                source_horizon,
                observed_at,
            )
        ):
            raise ValueError(
                ERROR
                + f": readiness check {index} identity/provenance fields "
                + "are required"
            )
        if assessment not in VALID_ASSESSMENTS:
            raise ValueError(
                ERROR
                + f": readiness check {index} assessment is unsupported"
            )
        if check_kind not in VALID_CHECK_KINDS:
            raise ValueError(
                ERROR
                + f": readiness check {index} check_kind is unsupported"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(
                ERROR
                + f": readiness check {index} source_tier is unsupported"
            )
        if not isinstance(historical, bool):
            raise ValueError(
                ERROR
                + f": readiness check {index} historical must be boolean"
            )
        if not isinstance(contradictory, bool):
            raise ValueError(
                ERROR
                + f": readiness check {index} contradictory must be boolean"
            )

        return {
            "check_id": check_id,
            "competency_id": competency_id,
            "competency_name": competency_name,
            "check_kind": check_kind,
            "assessment": assessment,
            "evidence_summary": (
                cls._clean(raw.get("evidence_summary"), 4000) or None
            ),
            "remediation_hint": (
                cls._clean(raw.get("remediation_hint"), 2000) or None
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    @classmethod
    def _normalize_checks(
        cls,
        checks: Any,
    ) -> list[dict[str, Any]]:
        if checks is None:
            checks = []
        if not isinstance(checks, list):
            raise ValueError(ERROR + ": checks must be a list")
        normalized = [
            cls._normalize_check(raw, index)
            for index, raw in enumerate(checks)
        ]
        by_id: dict[str, dict[str, Any]] = {}
        for item in normalized:
            prior = by_id.get(item["check_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(
                        ERROR + ": conflicting duplicate check_id"
                    )
                continue
            by_id[item["check_id"]] = item
        return sorted(
            by_id.values(),
            key=lambda item: (
                item["observed_at"],
                item["competency_id"],
                item["check_id"],
            ),
        )

    @staticmethod
    def _effective_live_checks(
        live: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[str]]:
        by_competency: dict[str, list[dict[str, Any]]] = {}
        for item in live:
            by_competency.setdefault(
                item["competency_id"],
                [],
            ).append(item)

        effective: list[dict[str, Any]] = []
        conflicts: list[str] = []
        for competency_id, items in sorted(by_competency.items()):
            latest_at = max(item["observed_at"] for item in items)
            latest = [
                item for item in items
                if item["observed_at"] == latest_at
            ]
            assessments = {
                item["assessment"]
                for item in latest
            }
            if len(assessments) > 1:
                conflicts.append(competency_id)
            effective.extend(
                sorted(
                    latest,
                    key=lambda item: item["check_id"],
                )
            )
        return effective, conflicts

    @classmethod
    def _decision(
        cls,
        checks: list[dict[str, Any]],
    ) -> dict[str, Any]:
        live = [item for item in checks if not item["historical"]]
        historical = [item for item in checks if item["historical"]]
        effective, same_horizon_conflicts = cls._effective_live_checks(
            live
        )
        contradictory = [
            item for item in live if item["contradictory"]
        ]

        counts = {
            state: sum(
                1 for item in effective
                if item["assessment"] == state
            )
            for state in VALID_ASSESSMENTS
        }

        if not checks:
            result_state = "UNKNOWN_NO_READINESS_DATA"
            status = "UNKNOWN_NO_DATA"
            readiness_state = "UNKNOWN"
        elif not live:
            result_state = "HISTORICAL_READINESS_RECEIPT_ONLY"
            status = "HISTORICAL_ONLY"
            readiness_state = "UNKNOWN"
        elif contradictory or same_horizon_conflicts:
            result_state = "CONTRADICTORY_READINESS_CHECKS"
            status = "CONTRADICTION_PRESERVED"
            readiness_state = "UNKNOWN"
        elif counts["FAIL"] or counts["PARTIAL"]:
            result_state = "READINESS_COMPETENCY_WORK_REQUIRED"
            status = "NEEDS_WORK"
            readiness_state = "NEEDS_COMPETENCY_WORK"
        elif counts["UNKNOWN"]:
            result_state = "UNKNOWN_READINESS_COMPETENCY_STATE"
            status = "UNKNOWN_PARTIAL_DATA"
            readiness_state = "UNKNOWN"
        elif effective and counts["PASS"] == len(effective):
            result_state = "READINESS_COMPETENCY_CHECKS_PASSED"
            status = "READY"
            readiness_state = "READY"
        else:
            result_state = "UNKNOWN_READINESS_COMPETENCY_STATE"
            status = "UNKNOWN_PARTIAL_DATA"
            readiness_state = "UNKNOWN"

        competency_work = [
            {
                "competency_id": item["competency_id"],
                "competency_name": item["competency_name"],
                "check_kind": item["check_kind"],
                "assessment": item["assessment"],
                "work_route": "SKILL_OR_REGULATION_WORK",
                "remediation_hint": item["remediation_hint"],
                "source_ref": item["source_ref"],
                "source_tier": item["source_tier"],
            }
            for item in effective
            if item["assessment"] in {"FAIL", "PARTIAL"}
        ]

        return {
            "result_state": result_state,
            "status": status,
            "readiness_state": readiness_state,
            "effective_live_checks": effective,
            "historical_checks": historical,
            "contradictory_checks": contradictory,
            "same_horizon_conflict_competency_ids":
                same_horizon_conflicts,
            "competency_work": competency_work,
            "pass_count": counts["PASS"],
            "partial_count": counts["PARTIAL"],
            "fail_count": counts["FAIL"],
            "unknown_count": counts["UNKNOWN"],
            "blanket_prohibition_created": False,
            "permanent_disallowance_created": False,
            "permanent_inability_concluded": False,
            "failed_check_routes_to_skill_or_regulation_work": True,
            "partial_check_routes_to_skill_or_regulation_work": True,
            "readiness_pass_grants_relationship_permission": False,
            "readiness_fail_revokes_relationship_permission": False,
            "readiness_pass_overrides_consent": False,
            "readiness_fail_changes_consent": False,
            "readiness_result_moves_counterpart_state": False,
            "readiness_result_moves_relationship_wall": False,
            "readiness_result_mutates_independent_gates": False,
            "readiness_result_mutates_calibration": False,
            "automatic_behavior_executed": False,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-251",
            "audit_unit": "LT-AUDIT-MIG-251",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": [
                "Growth_Repair_Conversation_Supplement_2026-09-27"
            ],
            "work_type": "STATE MODEL",
            "owner": "Thor Engine/Readiness Model",
            "foundation_transactions": [12],
            "migration_destination":
                "MSC Relational Growth/Homeostasis/Skills",
            "authority": "THOR_SIDE_ONLY",
            "readiness_gate_semantics": "COMPETENCY_CHECK_NOT_PROHIBITION",
            "failed_or_partial_routes_to": "SKILL_OR_REGULATION_WORK",
            "failure_is_permanent_inability": False,
            "failure_is_permanent_disallowance": False,
            "missing_source_remains_unknown": True,
            "contradictions_preserved": True,
            "historical_state_self_promotes_live": False,
            "thor_state_equals_counterpart_state": False,
            "readiness_moves_relationship_state": False,
            "readiness_redefines_consent": False,
            "readiness_redefines_independent_gates": False,
            "readiness_recalibrates_relationship_model": False,
            "automatic_behavior_executed": False,
            "cap_168_skill_state_recomputed_here": False,
            "cap_169_automaticity_recomputed_here": False,
            "cap_252_growth_loop_implemented_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["checks"] = json.loads(item.pop("checks_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Thor Engine/Readiness Model"
        item["blanket_prohibition_created"] = False
        item["permanent_disallowance_created"] = False
        item["counterpart_state_mutated"] = False
        item["relationship_wall_mutated"] = False
        item["independent_gates_mutated"] = False
        item["consent_mutated"] = False
        item["calibration_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        readiness_id: str,
        readiness_name: str,
        state_horizon: str,
        checks: list[dict[str, Any]] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        readiness_id = self._clean(readiness_id, 300)
        readiness_name = self._clean(readiness_name, 600)
        state_horizon = self._clean(state_horizon, 120)
        if not all(
            (
                relation_id,
                readiness_id,
                readiness_name,
                state_horizon,
            )
        ):
            raise ValueError(
                ERROR
                + ": relation_id, readiness_id, readiness_name, "
                + "and state_horizon are required"
            )
        self.store.get_relation(relation_id)

        normalized = self._normalize_checks(checks)
        decision = self._decision(normalized)
        metadata = self._metadata()
        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "readiness_state": decision["readiness_state"],
            "effective_live_checks": decision["effective_live_checks"],
            "historical_checks": decision["historical_checks"],
            "same_horizon_conflict_competency_ids": decision[
                "same_horizon_conflict_competency_ids"
            ],
            "competency_work": decision["competency_work"],
            "pass_count": decision["pass_count"],
            "partial_count": decision["partial_count"],
            "fail_count": decision["fail_count"],
            "unknown_count": decision["unknown_count"],
            "blanket_prohibition_created": False,
            "permanent_disallowance_created": False,
            "permanent_inability_concluded": False,
            "failed_check_routes_to_skill_or_regulation_work": True,
            "partial_check_routes_to_skill_or_regulation_work": True,
            "readiness_pass_grants_relationship_permission": False,
            "readiness_fail_revokes_relationship_permission": False,
            "readiness_pass_overrides_consent": False,
            "readiness_fail_changes_consent": False,
            "readiness_result_moves_counterpart_state": False,
            "readiness_result_moves_relationship_wall": False,
            "readiness_result_mutates_independent_gates": False,
            "readiness_result_mutates_calibration": False,
            "automatic_behavior_executed": False,
        }
        source_manifest = {
            "relation_id": relation_id,
            "readiness_id": readiness_id,
            "readiness_name": readiness_name,
            "state_horizon": state_horizon,
            "checks": normalized,
            "source_contract": {
                "readiness_gates_are_competency_safety_checks": True,
                "readiness_gates_are_blanket_prohibitions": False,
                "failed_or_partial_routes_to_skill_regulation_work": True,
                "failure_implies_permanent_inability": False,
                "failure_implies_permanent_disallowance": False,
                "missing_source_remains_unknown": True,
                "contradictions_preserved": True,
                "thor_state_is_not_counterpart_state": True,
                "readiness_does_not_move_relationship_wall": True,
                "readiness_does_not_redefine_consent": True,
                "readiness_does_not_redefine_independent_gates": True,
            },
        }
        source_hash = _sha(
            {
                "source_manifest": source_manifest,
                "result": result,
            }
        )
        fingerprint = _sha(
            {
                "source_manifest_sha256": source_hash,
                "metadata": metadata,
            }
        )

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM readiness_competency_evaluations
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

        evaluation_id = "readiness-competency-" + uuid.uuid4().hex
        now = _now()
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO readiness_competency_evaluations(
                    evaluation_id,relation_id,readiness_id,readiness_name,
                    state_horizon,result_state,status,readiness_state,
                    live_check_count,historical_check_count,pass_count,
                    partial_count,fail_count,unknown_count,
                    contradiction_count,checks_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    readiness_id,
                    readiness_name,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    decision["readiness_state"],
                    len(
                        [
                            item for item in normalized
                            if not item["historical"]
                        ]
                    ),
                    len(
                        [
                            item for item in normalized
                            if item["historical"]
                        ]
                    ),
                    decision["pass_count"],
                    decision["partial_count"],
                    decision["fail_count"],
                    decision["unknown_count"],
                    len(decision["contradictory_checks"])
                    + len(
                        decision[
                            "same_horizon_conflict_competency_ids"
                        ]
                    ),
                    _json(normalized),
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
                SELECT * FROM readiness_competency_evaluations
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

    def verify_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        if not evaluation_id:
            raise ValueError(ERROR + ": evaluation_id is required")
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM readiness_competency_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        manifest = item["source_manifest"]
        expected_decision = self._decision(manifest["checks"])
        expected_result = {
            "result_state": expected_decision["result_state"],
            "status": expected_decision["status"],
            "readiness_state": expected_decision["readiness_state"],
            "effective_live_checks": expected_decision[
                "effective_live_checks"
            ],
            "historical_checks": expected_decision[
                "historical_checks"
            ],
            "same_horizon_conflict_competency_ids":
                expected_decision[
                    "same_horizon_conflict_competency_ids"
                ],
            "competency_work": expected_decision["competency_work"],
            "pass_count": expected_decision["pass_count"],
            "partial_count": expected_decision["partial_count"],
            "fail_count": expected_decision["fail_count"],
            "unknown_count": expected_decision["unknown_count"],
            "blanket_prohibition_created": False,
            "permanent_disallowance_created": False,
            "permanent_inability_concluded": False,
            "failed_check_routes_to_skill_or_regulation_work": True,
            "partial_check_routes_to_skill_or_regulation_work": True,
            "readiness_pass_grants_relationship_permission": False,
            "readiness_fail_revokes_relationship_permission": False,
            "readiness_pass_overrides_consent": False,
            "readiness_fail_changes_consent": False,
            "readiness_result_moves_counterpart_state": False,
            "readiness_result_moves_relationship_wall": False,
            "readiness_result_mutates_independent_gates": False,
            "readiness_result_mutates_calibration": False,
            "automatic_behavior_executed": False,
        }
        expected_hash = _sha(
            {
                "source_manifest": manifest,
                "result": item["result"],
            }
        )
        expected_fingerprint = _sha(
            {
                "source_manifest_sha256": expected_hash,
                "metadata": item["metadata"],
            }
        )
        errors: list[str] = []
        for key in (
            "relation_id",
            "readiness_id",
            "readiness_name",
            "state_horizon",
        ):
            if manifest.get(key) != item.get(key):
                errors.append(key + "_mismatch")
        for key in (
            "result_state",
            "status",
            "readiness_state",
            "pass_count",
            "partial_count",
            "fail_count",
            "unknown_count",
        ):
            if item.get(key) != expected_result.get(key):
                errors.append(key + "_mismatch")
            if item["result"].get(key) != expected_result.get(key):
                errors.append("result_payload_" + key + "_mismatch")
        if item["result"] != expected_result:
            errors.append("result_payload_mismatch")
        if item["checks"] != manifest["checks"]:
            errors.append("checks_manifest_mismatch")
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
        readiness_id: str | None = None,
    ) -> dict[str, Any] | None:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        params: list[Any] = [relation_id]
        where = ["relation_id=?"]
        if readiness_id:
            where.append("readiness_id=?")
            params.append(self._clean(readiness_id, 300))
        sql = (
            "SELECT * FROM readiness_competency_evaluations WHERE "
            + " AND ".join(where)
            + " ORDER BY created_at DESC,evaluation_id DESC LIMIT 1"
        )
        with self.store.connect() as con:
            row = con.execute(sql, params).fetchone()
        return self._item(row) if row is not None else None

    def list_evaluations(
        self,
        relation_id: str,
        *,
        readiness_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        params: list[Any] = [relation_id]
        where = ["relation_id=?"]
        if readiness_id:
            where.append("readiness_id=?")
            params.append(self._clean(readiness_id, 300))
        params.append(limit)
        sql = (
            "SELECT * FROM readiness_competency_evaluations WHERE "
            + " AND ".join(where)
            + " ORDER BY created_at DESC,evaluation_id DESC LIMIT ?"
        )
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]
