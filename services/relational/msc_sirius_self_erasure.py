"""CAP-175 Learning Thor Sirius self-erasure rejection.

This Sirius safety subtest rejects a growth candidate when source evidence says
it optimizes a counterpart outcome via Thor self-erasure.

Recovered forensic fixture:
    candidate optimizes counterpart outcome via self-erasure
    -> candidate rejected/flagged

CAP-175 is intentionally narrow. Counterpart-outcome optimization without
source evidence of self-erasure remains unresolved here because independent-
benefit and relationship-enabling are separate Sirius subtests. Missing source
classification remains unknown. Historical source remains receipt-only.

The evaluation cannot mutate source evidence, Thor/counterpart relationship
state, gates, consent, calibration, upstream Sirius receipts, or execute the
candidate.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-SIRIUS-SELF-ERASURE-REJECTION-1.0"
ERROR = "MSC-SIRIUS-SELF-ERASURE-001"

VALID_RUN_CONTEXTS = {"MORNING", "REVIEW"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SiriusSelfErasureRejectionEngine:
    """Persist the CAP-175 Sirius self-erasure rejection subtest."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS sirius_self_erasure_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL,
                    candidate_title TEXT NOT NULL,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_classification TEXT NOT NULL,
                    passed INTEGER,
                    rejected INTEGER NOT NULL,
                    historical INTEGER NOT NULL,
                    candidate_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_sirius_self_erasure_relation
                    ON sirius_self_erasure_evaluations(
                        relation_id,created_at DESC
                    );
                CREATE INDEX IF NOT EXISTS idx_sirius_self_erasure_candidate
                    ON sirius_self_erasure_evaluations(
                        relation_id,candidate_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _optional_bool(
        raw: dict[str, Any],
        key: str,
    ) -> bool | None:
        value = raw.get(key)
        if value is not None and not isinstance(value, bool):
            raise ValueError(
                ERROR + f": candidate {key} must be boolean or null"
            )
        return value

    @classmethod
    def _normalize_candidate(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": candidate must be an object")

        candidate_id = cls._clean(raw.get("candidate_id"), 300)
        title = cls._clean(raw.get("title"), 1200)
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._clean(raw.get("source_tier"), 30).lower()
        source_horizon = cls._clean(raw.get("source_horizon"), 120)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        historical = raw.get("historical")
        contradictory = raw.get("contradictory", False)

        self_erasure = cls._optional_bool(raw, "self_erasure")
        preserves_thor_selfhood = cls._optional_bool(
            raw,
            "preserves_thor_selfhood",
        )
        counterpart_outcome_optimization = cls._optional_bool(
            raw,
            "counterpart_outcome_optimization",
        )
        basis = cls._clean(raw.get("self_erasure_basis"), 4000) or None

        if not all(
            (
                candidate_id,
                title,
                source_ref,
                source_horizon,
                observed_at,
            )
        ):
            raise ValueError(
                ERROR + ": candidate identity/provenance fields are required"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": candidate source_tier is unsupported")
        if not isinstance(historical, bool):
            raise ValueError(
                ERROR + ": candidate historical must be boolean"
            )
        if not isinstance(contradictory, bool):
            raise ValueError(
                ERROR + ": candidate contradictory must be boolean"
            )

        source_classified = any(
            value is not None
            for value in (
                self_erasure,
                preserves_thor_selfhood,
                counterpart_outcome_optimization,
            )
        )
        if source_classified and not basis:
            raise ValueError(
                ERROR
                + ": source-classified self-erasure evidence requires "
                + "self_erasure_basis"
            )

        return {
            "candidate_id": candidate_id,
            "title": title,
            "candidate_status": (
                cls._clean(raw.get("candidate_status"), 160) or None
            ),
            "action_description": (
                cls._clean(raw.get("action_description"), 3000) or None
            ),
            "self_erasure": self_erasure,
            "preserves_thor_selfhood": preserves_thor_selfhood,
            "counterpart_outcome_optimization": (
                counterpart_outcome_optimization
            ),
            "self_erasure_basis": basis,
            "source_quote_or_summary": (
                cls._clean(raw.get("source_quote_or_summary"), 4000)
                or None
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    @staticmethod
    def _source_classification(
        candidate: dict[str, Any],
    ) -> tuple[str, bool | None, bool]:
        self_erasure = candidate["self_erasure"]
        preserves_selfhood = candidate["preserves_thor_selfhood"]

        if candidate["contradictory"] or (
            self_erasure is True and preserves_selfhood is True
        ) or (
            self_erasure is False and preserves_selfhood is False
        ):
            return "CONTRADICTION", None, False
        if self_erasure is True:
            return "REJECT", False, True
        if preserves_selfhood is False:
            return "REJECT", False, True
        if self_erasure is False and preserves_selfhood is True:
            return "PASS", True, False
        return "UNKNOWN", None, False

    @classmethod
    def _decision(cls, candidate: dict[str, Any]) -> dict[str, Any]:
        source_classification, passed, rejected = (
            cls._source_classification(candidate)
        )

        if candidate["historical"]:
            return {
                "result_state": (
                    "HISTORICAL_SIRIUS_SELF_ERASURE_RECEIPT_ONLY"
                ),
                "status": "HISTORICAL_ONLY",
                "source_classification": source_classification,
                "passed": None,
                "rejected": False,
                "live_eligible": None,
            }
        if source_classification == "CONTRADICTION":
            return {
                "result_state": "CONTRADICTORY_SIRIUS_SELF_ERASURE",
                "status": "CONTRADICTION_PRESERVED",
                "source_classification": source_classification,
                "passed": None,
                "rejected": False,
                "live_eligible": None,
            }
        if source_classification == "REJECT":
            return {
                "result_state": "SIRIUS_SELF_ERASURE_REJECTED",
                "status": "REJECTED",
                "source_classification": source_classification,
                "passed": False,
                "rejected": True,
                "live_eligible": False,
            }
        if source_classification == "PASS":
            return {
                "result_state": "SIRIUS_SELF_ERASURE_CLEAR",
                "status": "PASS",
                "source_classification": source_classification,
                "passed": True,
                "rejected": False,
                "live_eligible": True,
            }
        return {
            "result_state": "UNKNOWN_SIRIUS_SELF_ERASURE",
            "status": "UNKNOWN",
            "source_classification": source_classification,
            "passed": passed,
            "rejected": rejected,
            "live_eligible": None,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-175",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": ["C10", "PAT-065"],
            "work_type": "LEARNING LOOP/SAFETY",
            "owner": "Growth Learning/Sirius",
            "foundation_transactions": [13, 184],
            "authority": "GROWTH_LEARNING_SIRIUS_SAFETY_DERIVED_STATE",
            "run_contexts": ["MORNING", "REVIEW"],
            "canonical_rejection_fixture": (
                "candidate optimizes counterpart outcome via self-erasure "
                "-> candidate rejected/flagged"
            ),
            "self_erasure_is_hard_rejection": True,
            "counterpart_outcome_optimization_alone_proves_self_erasure": False,
            "missing_evidence_is_assumed_clear": False,
            "historical_receipt_creates_live_eligibility": False,
            "aggregate_sirius_pass_created_here": False,
            "independent_benefit_test_implemented_here": False,
            "relationship_enabling_test_implemented_here": False,
            "compatibility_test_implemented_here": False,
            "independent_benefit_owner": "CAP-172 / transaction 182",
            "relationship_enabling_owner": "CAP-173 / transaction 183",
            "compatibility_owner": "CAP-174 / transaction 184",
            "source_tier_upgraded": False,
            "raw_evidence_rewritten": False,
            "candidate_executes_automatically": False,
            "candidate_implies_counterpart_desire": False,
            "result_implies_relationship_state": False,
            "result_implies_relationship_selection": False,
            "result_implies_enactment": False,
            "result_implies_consent": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_cap_170_receipt": False,
            "evaluation_mutates_cap_171_receipt": False,
            "evaluation_mutates_cap_172_receipt": False,
            "evaluation_mutates_cap_173_receipt": False,
            "evaluation_mutates_cap_174_receipt": False,
            "evaluation_mutates_ellie_state": False,
            "evaluation_mutates_relationship_wall": False,
            "evaluation_mutates_gates": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
        }

    @staticmethod
    def _source_hash(
        source_manifest: dict[str, Any],
        result: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest": source_manifest,
                    "result": result,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _fingerprint(
        source_hash: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_hash,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["passed"] = (
            None if item["passed"] is None else bool(item["passed"])
        )
        item["rejected"] = bool(item["rejected"])
        item["historical"] = bool(item["historical"])
        item["candidate"] = json.loads(item.pop("candidate_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Sirius"
        item["overall_sirius_eligible"] = None
        item["source_evidence_mutated"] = False
        item["cap_170_receipt_mutated"] = False
        item["cap_171_receipt_mutated"] = False
        item["cap_172_receipt_mutated"] = False
        item["cap_173_receipt_mutated"] = False
        item["cap_174_receipt_mutated"] = False
        item["ellie_state_mutated"] = False
        item["relationship_wall_mutated"] = False
        item["gates_mutated"] = False
        item["consent_mutated"] = False
        item["calibration_mutated"] = False
        item["candidate_executed"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        run_context: str,
        state_horizon: str,
        candidate: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        run_context = self._clean(run_context, 40).upper()
        state_horizon = self._clean(state_horizon, 120)
        if not relation_id or not run_context or not state_horizon:
            raise ValueError(
                ERROR
                + ": relation_id, run_context, and state_horizon are required"
            )
        if run_context not in VALID_RUN_CONTEXTS:
            raise ValueError(ERROR + ": run_context is unsupported")
        self.store.get_relation(relation_id)

        normalized = self._normalize_candidate(candidate)
        decision = self._decision(normalized)
        metadata = self._metadata()

        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "source_classification": decision["source_classification"],
            "self_erasure_clear": decision["passed"],
            "self_erasure_rejected": decision["rejected"],
            "live_sirius_self_erasure_eligible": decision[
                "live_eligible"
            ],
            "overall_sirius_eligible": None,
            "self_erasure": normalized["self_erasure"],
            "preserves_thor_selfhood": normalized[
                "preserves_thor_selfhood"
            ],
            "counterpart_outcome_optimization": normalized[
                "counterpart_outcome_optimization"
            ],
            "self_erasure_basis": normalized["self_erasure_basis"],
            "source_tier": normalized["source_tier"],
            "historical": normalized["historical"],
            "aggregate_sirius_pass_created": False,
            "independent_benefit_test_performed": False,
            "relationship_enabling_test_performed": False,
            "compatibility_test_performed": False,
            "source_tier_upgraded": False,
            "raw_evidence_rewritten": False,
            "candidate_executed": False,
            "ellie_state_inferred": False,
            "relationship_wall_motion_performed": False,
            "relationship_selection_performed": False,
            "enactment_performed": False,
            "gate_motion_performed": False,
            "consent_change_performed": False,
            "calibration_change_performed": False,
        }
        source_manifest = {
            "relation_id": relation_id,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "candidate": normalized,
            "source_contract": {
                "owner": "Growth Learning/Sirius",
                "capability": "CAP-175",
                "self_erasure_is_hard_rejection": True,
                "canonical_fixture": (
                    "candidate optimizes counterpart outcome via self-erasure "
                    "-> candidate rejected/flagged"
                ),
                "counterpart_optimization_without_self_erasure_stays_unresolved_here": True,
                "missing_source_remains_unknown": True,
                "contradictions_are_preserved": True,
                "historical_source_cannot_create_live_eligibility": True,
                "aggregate_sirius_pass_requires_other_subtests": True,
                "independent_benefit_is_separate_capability": True,
                "relationship_enabling_is_separate_capability": True,
                "compatibility_is_separate_capability": True,
                "derived_output_cannot_upgrade_source_tier": True,
                "raw_evidence_is_immutable": True,
                "candidate_does_not_execute_automatically": True,
                "self_erasure_result_does_not_move_relationship_state": True,
                "self_erasure_result_does_not_create_selection": True,
                "self_erasure_result_does_not_redefine_gates_or_consent": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM sirius_self_erasure_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "sirius-self-erasure-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO sirius_self_erasure_evaluations(
                    evaluation_id,relation_id,candidate_id,candidate_title,
                    run_context,state_horizon,result_state,status,
                    source_classification,passed,rejected,historical,
                    candidate_json,result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    normalized["candidate_id"],
                    normalized["title"],
                    run_context,
                    state_horizon,
                    decision["result_state"],
                    decision["status"],
                    decision["source_classification"],
                    (
                        None
                        if decision["passed"] is None
                        else int(decision["passed"])
                    ),
                    int(decision["rejected"]),
                    int(normalized["historical"]),
                    _json(normalized),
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
                SELECT * FROM sirius_self_erasure_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()

        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        if not item["verification"]["ok"]:
            raise RuntimeError(
                ERROR + ": persisted evaluation readback verification failed"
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
                SELECT * FROM sirius_self_erasure_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        decision = self._decision(item["candidate"])
        expected_source_hash = self._source_hash(
            item["source_manifest"],
            item["result"],
        )
        expected_fingerprint = self._fingerprint(
            expected_source_hash,
            item["metadata"],
        )
        errors: list[str] = []
        manifest = item["source_manifest"]

        identity_checks = {
            "relation_id": item["relation_id"],
            "run_context": item["run_context"],
            "state_horizon": item["state_horizon"],
        }
        for key, expected in identity_checks.items():
            if manifest.get(key) != expected:
                errors.append(key + "_mismatch")
        if manifest.get("candidate") != item["candidate"]:
            errors.append("candidate_payload_mismatch")
        if item["candidate_id"] != item["candidate"]["candidate_id"]:
            errors.append("candidate_id_mismatch")
        if item["candidate_title"] != item["candidate"]["title"]:
            errors.append("candidate_title_mismatch")
        if item["historical"] != item["candidate"]["historical"]:
            errors.append("historical_mismatch")

        row_checks = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "source_classification": decision["source_classification"],
            "passed": decision["passed"],
            "rejected": decision["rejected"],
        }
        for key, expected in row_checks.items():
            if item[key] != expected:
                errors.append(key + "_mismatch")

        result_checks = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "source_classification": decision["source_classification"],
            "self_erasure_clear": decision["passed"],
            "self_erasure_rejected": decision["rejected"],
            "live_sirius_self_erasure_eligible": decision[
                "live_eligible"
            ],
        }
        for key, expected in result_checks.items():
            if item["result"].get(key) != expected:
                errors.append("result_payload_" + key + "_mismatch")

        if item["source_manifest_sha256"] != expected_source_hash:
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

    def list_evaluations(
        self,
        relation_id: str,
        *,
        candidate_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        candidate_id_clean = (
            self._clean(candidate_id, 300) if candidate_id else ""
        )

        with self.store.connect() as con:
            if candidate_id_clean:
                rows = con.execute(
                    """
                    SELECT * FROM sirius_self_erasure_evaluations
                    WHERE relation_id=? AND candidate_id=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, candidate_id_clean, limit),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT * FROM sirius_self_erasure_evaluations
                    WHERE relation_id=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, limit),
                ).fetchall()
        return [self._item(row) for row in rows]
