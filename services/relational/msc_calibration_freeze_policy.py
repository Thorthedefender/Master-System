"""CAP-137 Learning Thor calibration freeze policy.

The recovered source freezes validated calibration against material motion unless
there is governed new source evidence or an explicit confirmed model-bug
correction. Candidate residuals may be staged, but residual magnitude, repeated
model execution, live wall recentering, or simulator output cannot unfreeze a
promoted threshold calibration by themselves.

This engine emits an append-only policy receipt only. Eligibility means
"allowed to proceed to later validation", never automatic center movement,
promotion, source rewrite, or historical overwrite.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-CALIBRATION-FREEZE-POLICY-1.0"
ERROR = "MSC-RC-CALIBRATION-FREEZE-POLICY-001"
PRIMARY_AUTHORITY_LAW = "AUTH-034"
AUTHORITY_LAWS = (
    "AUTH-024",
    "AUTH-027",
    "AUTH-032",
    "AUTH-034",
    "AUTH-038",
    "AUTH-039",
)
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}
REQUIRED_WRITE_RULES = {
    "never_overwrite_previous_version": True,
    "promote_only_after_validation": True,
    "new_source_required_for_material_motion_unless_model_bug_correction": True,
    "growth_engine_may_stage_candidate_updates": True,
    "growth_engine_may_promote_without_replay_validation": False,
}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CalibrationFreezePolicyEngine:
    """Evaluate whether a frozen calibration may enter later validation."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS calibration_freeze_policy_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_lineage_id TEXT NOT NULL,
                    source_version TEXT NOT NULL,
                    semantic_schema TEXT NOT NULL,
                    source_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    freeze_active INTEGER NOT NULL,
                    material_motion_eligible INTEGER NOT NULL,
                    eligibility_basis TEXT NOT NULL,
                    candidate_residual_json TEXT NOT NULL,
                    new_source_json TEXT NOT NULL,
                    model_bug_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_calibration_freeze_policy
                    ON calibration_freeze_policy_evaluations(
                        relation_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    def _load_lineage(
        self,
        *,
        relation_id: str,
        source_lineage_id: str,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM relational_calibration_source_lineage
                WHERE lineage_id=? AND relation_id=?
                """,
                (source_lineage_id, relation_id),
            ).fetchone()
        if row is None:
            raise ValueError(
                ERROR + ": source calibration lineage does not belong to relation"
            )
        item = dict(row)
        try:
            payload = json.loads(item.pop("payload_json"))
        except Exception as exc:
            raise ValueError(ERROR + ": source calibration payload is invalid") from exc
        item["payload"] = payload if isinstance(payload, dict) else {}

        if item.get("source_kind") != "learning_thor_calibration_state":
            raise ValueError(
                ERROR + ": source lineage is not Learning Thor calibration state"
            )
        if item.get("semantic_schema") != "LT-RS-ACTION-SEM-0.1":
            raise ValueError(ERROR + ": unsupported action semantic schema")
        if "PROMOTED" not in str(item.get("source_status") or "").upper():
            raise ValueError(ERROR + ": source calibration status is not promoted")
        if not bool(item.get("legacy_promoted")):
            raise ValueError(ERROR + ": source calibration is not promoted lineage")
        if bool(item.get("runnable_profile_created")):
            raise ValueError(
                ERROR + ": freeze policy requires immutable source lineage, not a runnable back-solved profile"
            )

        write_rules = item["payload"].get("write_rules")
        if not isinstance(write_rules, dict):
            raise ValueError(ERROR + ": source calibration write_rules are missing")
        for key, expected in REQUIRED_WRITE_RULES.items():
            if write_rules.get(key) is not expected:
                raise ValueError(
                    ERROR + f": source calibration write rule mismatch: {key}"
                )

        return {
            "lineage_id": item["lineage_id"],
            "relation_id": item["relation_id"],
            "version": item["version"],
            "semantic_schema": item["semantic_schema"],
            "source_status": item["source_status"],
            "source_kind": item["source_kind"],
            "source_ref": item["source_ref"],
            "source_revision_id": item["source_revision_id"],
            "source_horizon": item["source_horizon"],
            "legacy_promoted": bool(item["legacy_promoted"]),
            "runnable_profile_created": bool(item["runnable_profile_created"]),
            "write_rules": {
                key: write_rules[key]
                for key in REQUIRED_WRITE_RULES
            },
        }

    @classmethod
    def _normalize_candidate_residual(
        cls,
        value: Any,
    ) -> dict[str, Any] | None:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": candidate_residual must be an object")
        candidate_key = cls._clean(value.get("candidate_key"), 300)
        source_ref = cls._clean(value.get("source_ref"), 2000)
        source_tier = cls._clean(value.get("source_tier"), 30).lower()
        source_horizon = cls._clean(value.get("source_horizon"), 120)
        requested = value.get("material_motion_requested")
        if not all((candidate_key, source_ref, source_horizon)):
            raise ValueError(
                ERROR + ": candidate residual identity/provenance fields are required"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": candidate residual source_tier is unsupported")
        if not isinstance(requested, bool):
            raise ValueError(
                ERROR + ": candidate residual material_motion_requested must be boolean"
            )
        residual = value.get("residual_value")
        if isinstance(residual, bool):
            raise ValueError(ERROR + ": candidate residual value must be numeric")
        try:
            residual_number = float(residual)
        except (TypeError, ValueError):
            raise ValueError(ERROR + ": candidate residual value must be numeric")
        if not math.isfinite(residual_number):
            raise ValueError(ERROR + ": candidate residual value must be finite")
        runtime_eligible = value.get("runtime_eligible", False)
        if not isinstance(runtime_eligible, bool):
            raise ValueError(
                ERROR + ": candidate residual runtime_eligible must be boolean"
            )
        return {
            "candidate_key": candidate_key,
            "residual_value": residual_number,
            "material_motion_requested": requested,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "runtime_eligible": runtime_eligible,
            "residual_is_tracked_here": False,
            "residual_magnitude_unfreezes_calibration": False,
        }

    @classmethod
    def _normalize_new_source(cls, value: Any) -> dict[str, Any] | None:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": new_source must be an object")
        source_ref = cls._clean(value.get("source_ref"), 2000)
        revision = cls._clean(value.get("source_revision_id"), 128).lower()
        source_tier = cls._clean(value.get("source_tier"), 30).lower()
        source_horizon = cls._clean(value.get("source_horizon"), 120)
        is_new = value.get("is_new_since_calibration_horizon")
        runtime_eligible = value.get("runtime_eligible", False)
        if not all((source_ref, revision, source_horizon)):
            raise ValueError(ERROR + ": new source identity/provenance fields are required")
        if len(revision) != 64 or any(ch not in "0123456789abcdef" for ch in revision):
            raise ValueError(ERROR + ": new source revision must be sha256")
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": new source source_tier is unsupported")
        if not isinstance(is_new, bool):
            raise ValueError(
                ERROR + ": is_new_since_calibration_horizon must be boolean"
            )
        if not isinstance(runtime_eligible, bool):
            raise ValueError(ERROR + ": new source runtime_eligible must be boolean")
        return {
            "source_ref": source_ref,
            "source_revision_id": revision,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "is_new_since_calibration_horizon": is_new,
            "runtime_eligible": runtime_eligible,
        }

    @classmethod
    def _normalize_model_bug(cls, value: Any) -> dict[str, Any] | None:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": model_bug must be an object")
        bug_id = cls._clean(value.get("bug_id"), 300)
        source_ref = cls._clean(value.get("source_ref"), 2000)
        correction_scope = cls._clean(value.get("correction_scope"), 2000)
        confirmed = value.get("confirmed")
        if not all((bug_id, source_ref, correction_scope)):
            raise ValueError(
                ERROR + ": model bug identity, source_ref, and correction_scope are required"
            )
        if not isinstance(confirmed, bool):
            raise ValueError(ERROR + ": model bug confirmed must be boolean")
        return {
            "bug_id": bug_id,
            "source_ref": source_ref,
            "correction_scope": correction_scope,
            "confirmed": confirmed,
        }

    @staticmethod
    def _decision(
        residual: dict[str, Any] | None,
        new_source: dict[str, Any] | None,
        model_bug: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if residual is None:
            return {
                "result_state": "UNKNOWN_MISSING_CANDIDATE_RESIDUAL",
                "status": "UNKNOWN_NO_DATA",
                "freeze_active": True,
                "material_motion_eligible": False,
                "eligibility_basis": "MISSING_CANDIDATE_RESIDUAL",
            }

        motion_requested = residual["material_motion_requested"]
        new_source_qualifies = bool(
            new_source
            and new_source["is_new_since_calibration_horizon"]
        )
        model_bug_qualifies = bool(model_bug and model_bug["confirmed"])

        if not motion_requested:
            return {
                "result_state": "FREEZE_ACTIVE_NO_MATERIAL_MOTION_REQUEST",
                "status": "FROZEN",
                "freeze_active": True,
                "material_motion_eligible": False,
                "eligibility_basis": "NO_MATERIAL_MOTION_REQUEST",
            }
        if new_source_qualifies and model_bug_qualifies:
            return {
                "result_state": "MATERIAL_MOTION_ELIGIBLE_NEW_SOURCE_AND_MODEL_BUG_PENDING_VALIDATION",
                "status": "ELIGIBLE_PENDING_VALIDATION",
                "freeze_active": False,
                "material_motion_eligible": True,
                "eligibility_basis": "NEW_GOVERNED_SOURCE_AND_CONFIRMED_MODEL_BUG",
            }
        if new_source_qualifies:
            return {
                "result_state": "MATERIAL_MOTION_ELIGIBLE_NEW_SOURCE_PENDING_VALIDATION",
                "status": "ELIGIBLE_PENDING_VALIDATION",
                "freeze_active": False,
                "material_motion_eligible": True,
                "eligibility_basis": "NEW_GOVERNED_SOURCE",
            }
        if model_bug_qualifies:
            return {
                "result_state": "MATERIAL_MOTION_ELIGIBLE_MODEL_BUG_PENDING_VALIDATION",
                "status": "ELIGIBLE_PENDING_VALIDATION",
                "freeze_active": False,
                "material_motion_eligible": True,
                "eligibility_basis": "CONFIRMED_MODEL_BUG_CORRECTION",
            }
        return {
            "result_state": "CALIBRATION_FROZEN_NO_NEW_SOURCE_OR_MODEL_BUG",
            "status": "FROZEN",
            "freeze_active": True,
            "material_motion_eligible": False,
            "eligibility_basis": "NO_NEW_GOVERNED_SOURCE_OR_CONFIRMED_MODEL_BUG",
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-137",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_contract_class": "EXPLICIT_CALIBRATION_DERIVED",
            "source_evidence": "C07; wall rules",
            "work_type": "CALIBRATION",
            "owner": "Calibration/Freeze Policy",
            "foundation_transactions": [10],
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "output_source_tier": "tier3",
            "candidate_residual_magnitude_can_unfreeze": False,
            "repeated_model_run_can_unfreeze": False,
            "simulator_output_can_unfreeze": False,
            "live_wall_recenter_can_unfreeze_thresholds": False,
            "new_governed_source_can_enter_validation": True,
            "confirmed_model_bug_can_enter_validation": True,
            "eligibility_is_promotion": False,
            "eligibility_is_center_movement": False,
            "candidate_staging_allowed_while_frozen": True,
            "promotion_requires_validation": True,
            "promotion_without_replay_validation_allowed": False,
            "previous_version_overwritten": False,
            "derived_output_can_upgrade_source_tier": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_thresholds": False,
            "evaluation_mutates_calibration_overlay": False,
            "evaluation_promotes_calibration_profile": False,
            "evaluation_overwrites_prior_calibration": False,
            "historical_residual_self_promotes_live": False,
            "late_historical_new_source_can_enter_validation": True,
            "late_historical_new_source_becomes_live_state": False,
            "cap_138_center_hold_implemented_here": False,
            "cap_139_confidence_strengthening_implemented_here": False,
            "cap_196_residual_tracking_implemented_here": False,
            "cap_197_candidate_staging_implemented_here": False,
            "cap_198_historical_replay_validation_implemented_here": False,
            "cap_199_append_only_promotion_implemented_here": False,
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
        item["freeze_active"] = bool(item["freeze_active"])
        item["material_motion_eligible"] = bool(
            item["material_motion_eligible"]
        )
        item["candidate_residual"] = json.loads(
            item.pop("candidate_residual_json")
        )
        item["new_source"] = json.loads(item.pop("new_source_json"))
        item["model_bug"] = json.loads(item.pop("model_bug_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Calibration/Freeze Policy"
        item["source_evidence_mutated"] = False
        item["wall_mutated"] = False
        item["thresholds_mutated"] = False
        item["profile_promoted"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        source_lineage_id: str,
        candidate_residual: dict[str, Any] | None,
        new_source: dict[str, Any] | None = None,
        model_bug: dict[str, Any] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        source_lineage_id = self._clean(source_lineage_id, 300)
        if not relation_id or not source_lineage_id:
            raise ValueError(
                ERROR + ": relation_id and source_lineage_id are required"
            )

        lineage = self._load_lineage(
            relation_id=relation_id,
            source_lineage_id=source_lineage_id,
        )
        residual = self._normalize_candidate_residual(candidate_residual)
        source = self._normalize_new_source(new_source)
        bug = self._normalize_model_bug(model_bug)
        decision = self._decision(residual, source, bug)
        metadata = self._metadata()

        source_manifest = {
            "calibration_lineage": lineage,
            "candidate_residual": residual,
            "new_source": source,
            "model_bug": bug,
            "source_contract": {
                "new_source_required_for_material_motion_unless_model_bug_correction": True,
                "never_overwrite_previous_version": True,
                "promote_only_after_validation": True,
                "growth_engine_may_stage_candidate_updates": True,
                "growth_engine_may_promote_without_replay_validation": False,
                "no_new_source_repeated_run_result": "NO_MATERIAL_THRESHOLD_CHANGE",
            },
        }
        result = {
            **decision,
            "candidate_can_be_staged": residual is not None,
            "promotion_performed": False,
            "threshold_motion_performed": False,
            "wall_motion_performed": False,
            "previous_version_overwritten": False,
            "requires_later_validation": bool(
                decision["material_motion_eligible"]
            ),
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM calibration_freeze_policy_evaluations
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

        evaluation_id = "rel-cal-freeze-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO calibration_freeze_policy_evaluations(
                    evaluation_id,relation_id,source_lineage_id,
                    source_version,semantic_schema,source_horizon,
                    result_state,status,freeze_active,
                    material_motion_eligible,eligibility_basis,
                    candidate_residual_json,new_source_json,model_bug_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    source_lineage_id,
                    lineage["version"],
                    lineage["semantic_schema"],
                    lineage["source_horizon"],
                    decision["result_state"],
                    decision["status"],
                    int(decision["freeze_active"]),
                    int(decision["material_motion_eligible"]),
                    decision["eligibility_basis"],
                    _json(residual),
                    _json(source),
                    _json(bug),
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
                SELECT * FROM calibration_freeze_policy_evaluations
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
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM calibration_freeze_policy_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        return [self._item(row) for row in rows]

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM calibration_freeze_policy_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        errors: list[str] = []
        source = item["source_manifest"]
        lineage = source.get("calibration_lineage")
        residual = source.get("candidate_residual")
        new_source = source.get("new_source")
        model_bug = source.get("model_bug")
        source_contract = source.get("source_contract")

        if not isinstance(lineage, dict):
            errors.append("calibration_lineage_not_object")
            lineage = {}
        if lineage.get("lineage_id") != item["source_lineage_id"]:
            errors.append("source_lineage_id_mismatch")
        if lineage.get("relation_id") != item["relation_id"]:
            errors.append("source_relation_mismatch")
        if lineage.get("version") != item["source_version"]:
            errors.append("source_version_mismatch")
        if lineage.get("semantic_schema") != item["semantic_schema"]:
            errors.append("semantic_schema_mismatch")
        if lineage.get("source_horizon") != item["source_horizon"]:
            errors.append("source_horizon_mismatch")
        if lineage.get("write_rules") != REQUIRED_WRITE_RULES:
            errors.append("write_rules_mismatch")
        if not isinstance(source_contract, dict):
            errors.append("source_contract_not_object")

        expected_decision = self._decision(
            residual if isinstance(residual, dict) else None,
            new_source if isinstance(new_source, dict) else None,
            model_bug if isinstance(model_bug, dict) else None,
        )
        if expected_decision["result_state"] != item["result_state"]:
            errors.append("result_state_mismatch")
        if expected_decision["status"] != item["status"]:
            errors.append("status_mismatch")
        if expected_decision["freeze_active"] != item["freeze_active"]:
            errors.append("freeze_active_mismatch")
        if (
            expected_decision["material_motion_eligible"]
            != item["material_motion_eligible"]
        ):
            errors.append("material_motion_eligible_mismatch")
        if expected_decision["eligibility_basis"] != item["eligibility_basis"]:
            errors.append("eligibility_basis_mismatch")
        if item["candidate_residual"] != residual:
            errors.append("candidate_residual_mismatch")
        if item["new_source"] != new_source:
            errors.append("new_source_mismatch")
        if item["model_bug"] != model_bug:
            errors.append("model_bug_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        result = {
            **expected_decision,
            "candidate_can_be_staged": residual is not None,
            "promotion_performed": False,
            "threshold_motion_performed": False,
            "wall_motion_performed": False,
            "previous_version_overwritten": False,
            "requires_later_validation": bool(
                expected_decision["material_motion_eligible"]
            ),
        }
        expected_hash = self._source_hash(source, result)
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            item["source_manifest_sha256"],
            item["metadata"],
        )
        if expected_fingerprint != item["evaluation_fingerprint"]:
            errors.append("evaluation_fingerprint_mismatch")

        return {
            "ok": not errors,
            "evaluation_id": evaluation_id,
            "schema": SCHEMA,
            "errors": errors,
            "source_manifest_sha256": item["source_manifest_sha256"],
            "evaluation_fingerprint": item["evaluation_fingerprint"],
            "source_evidence_mutated": False,
            "wall_mutated": False,
            "thresholds_mutated": False,
            "profile_promoted": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "REQUIRED_WRITE_RULES",
    "SCHEMA",
    "CalibrationFreezePolicyEngine",
]
