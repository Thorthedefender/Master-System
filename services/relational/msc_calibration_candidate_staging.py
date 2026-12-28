"""CAP-197 Learning Thor calibration candidate staging.

Learning Thor separates calibration mutation into an explicit lifecycle:
stage candidate -> historical replay/validate -> append-only promotion. A new
residual, model mismatch, model-bug correction, or valid naturalistic anchor may
justify staging a candidate, but staging is not validation and never changes
the controlling calibration by itself.

This engine persists immutable candidate-stage receipts with the exact trigger,
proposal, and anchor history needed by later replay validation. It preserves
excluded/censored/pending evidence and contradictions rather than converting
them into support.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-CALIBRATION-CANDIDATE-STAGING-1.0"
ERROR = "MSC-RC-CALIBRATION-CANDIDATE-STAGING-001"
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
VALID_TRIGGER_KINDS = {
    "RESIDUAL",
    "NEW_ANCHOR",
    "MODEL_MISMATCH",
    "MODEL_BUG_CORRECTION",
}
VALID_ANCHOR_KINDS = {
    "OCCURRENCE",
    "CLEAN_NONOCCURRENCE",
    "GATE_CENSORED",
    "INVALID_POSITIVE",
    "PENDING_UNREAD",
    "SHORT_UNRESOLVED",
    "CONTRADICTORY",
}
USABLE_ANCHOR_KINDS = {"OCCURRENCE", "CLEAN_NONOCCURRENCE"}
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


def _json_copy(value: Any, field: str) -> Any:
    try:
        return json.loads(_json(value))
    except (TypeError, ValueError) as exc:
        raise ValueError(ERROR + f": {field} must be JSON serializable") from exc


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CalibrationCandidateStagingEngine:
    """Stage calibration candidates without validating or promoting them."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS calibration_candidate_staging_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_lineage_id TEXT NOT NULL,
                    source_version TEXT NOT NULL,
                    semantic_schema TEXT NOT NULL,
                    source_horizon TEXT NOT NULL,
                    candidate_key TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    candidate_staged INTEGER NOT NULL,
                    usable_anchor_count INTEGER NOT NULL,
                    excluded_anchor_count INTEGER NOT NULL,
                    contradiction_anchor_count INTEGER NOT NULL,
                    historical_anchor_count INTEGER NOT NULL,
                    trigger_json TEXT NOT NULL,
                    proposal_json TEXT NOT NULL,
                    anchor_history_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_calibration_candidate_staging
                    ON calibration_candidate_staging_evaluations(
                        relation_id,candidate_key,created_at DESC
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
            raise ValueError(
                ERROR + ": source calibration payload is invalid"
            ) from exc
        item["payload"] = payload if isinstance(payload, dict) else {}

        if item.get("source_kind") != "learning_thor_calibration_state":
            raise ValueError(
                ERROR + ": source lineage is not Learning Thor calibration state"
            )
        if item.get("semantic_schema") != "LT-RS-ACTION-SEM-0.1":
            raise ValueError(ERROR + ": unsupported action semantic schema")
        if "PROMOTED" not in str(item.get("source_status") or "").upper():
            raise ValueError(
                ERROR + ": source calibration status is not promoted"
            )
        if not bool(item.get("legacy_promoted")):
            raise ValueError(
                ERROR + ": source calibration is not promoted lineage"
            )
        if bool(item.get("runnable_profile_created")):
            raise ValueError(
                ERROR
                + ": candidate staging requires immutable source lineage, "
                "not a runnable back-solved profile"
            )

        write_rules = item["payload"].get("write_rules")
        if not isinstance(write_rules, dict):
            raise ValueError(
                ERROR + ": source calibration write_rules are missing"
            )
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
    def _normalize_trigger(cls, value: Any) -> dict[str, Any] | None:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": trigger must be an object")
        kind = cls._clean(value.get("trigger_kind"), 80).upper()
        trigger_ref = cls._clean(value.get("trigger_ref"), 2000)
        source_ref = cls._clean(value.get("source_ref"), 2000)
        source_horizon = cls._clean(value.get("source_horizon"), 120)
        source_tier = cls._clean(value.get("source_tier"), 30).lower()
        runtime_eligible = value.get("runtime_eligible")
        if kind not in VALID_TRIGGER_KINDS:
            raise ValueError(ERROR + ": trigger_kind is unsupported")
        if not all((trigger_ref, source_ref, source_horizon)):
            raise ValueError(
                ERROR + ": trigger identity/provenance fields are required"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": trigger source_tier is unsupported")
        if not isinstance(runtime_eligible, bool):
            raise ValueError(
                ERROR + ": trigger runtime_eligible must be boolean"
            )
        return {
            "trigger_kind": kind,
            "trigger_ref": trigger_ref,
            "source_ref": source_ref,
            "source_horizon": source_horizon,
            "source_tier": source_tier,
            "runtime_eligible": runtime_eligible,
        }

    @classmethod
    def _normalize_proposal(cls, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": proposal must be an object")
        target_key = cls._clean(value.get("target_key"), 300)
        reason = cls._clean(value.get("reason"), 4000)
        material_motion = value.get("material_motion_requested")
        if not target_key or not reason:
            raise ValueError(
                ERROR + ": proposal target_key and reason are required"
            )
        if not isinstance(material_motion, bool):
            raise ValueError(
                ERROR + ": proposal material_motion_requested must be boolean"
            )
        return {
            "target_key": target_key,
            "previous_state": _json_copy(
                value.get("previous_state"),
                "proposal previous_state",
            ),
            "candidate_state": _json_copy(
                value.get("candidate_state"),
                "proposal candidate_state",
            ),
            "delta": _json_copy(value.get("delta"), "proposal delta"),
            "reason": reason,
            "material_motion_requested": material_motion,
        }

    @classmethod
    def _normalize_anchor(cls, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": every anchor must be an object")
        anchor_id = cls._clean(value.get("anchor_id"), 300)
        metric_key = cls._clean(value.get("metric_key"), 300)
        kind = cls._clean(value.get("anchor_kind"), 80).upper()
        source_ref = cls._clean(value.get("source_ref"), 2000)
        source_horizon = cls._clean(value.get("source_horizon"), 120)
        source_tier = cls._clean(value.get("source_tier"), 30).lower()
        source_basis = cls._clean(value.get("source_basis"), 4000)
        runtime_eligible = value.get("runtime_eligible")
        if not all(
            (
                anchor_id,
                metric_key,
                source_ref,
                source_horizon,
                source_basis,
            )
        ):
            raise ValueError(
                ERROR + ": anchor identity, metric, and provenance are required"
            )
        if kind not in VALID_ANCHOR_KINDS:
            raise ValueError(ERROR + ": anchor_kind is unsupported")
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + ": anchor source_tier is unsupported")
        if not isinstance(runtime_eligible, bool):
            raise ValueError(
                ERROR + ": anchor runtime_eligible must be boolean"
            )
        return {
            "anchor_id": anchor_id,
            "metric_key": metric_key,
            "anchor_kind": kind,
            "source_ref": source_ref,
            "source_horizon": source_horizon,
            "source_tier": source_tier,
            "source_basis": source_basis,
            "runtime_eligible": runtime_eligible,
            "payload": _json_copy(
                value.get("payload") if "payload" in value else {},
                "anchor payload",
            ),
        }

    @classmethod
    def _normalize_history(cls, value: Any) -> list[dict[str, Any]]:
        if value is None:
            value = []
        if not isinstance(value, list):
            raise ValueError(ERROR + ": anchor_history must be a list")
        by_id: dict[str, dict[str, Any]] = {}
        for raw in value:
            item = cls._normalize_anchor(raw)
            prior = by_id.get(item["anchor_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(
                        ERROR + ": conflicting duplicate anchor_id"
                    )
                continue
            by_id[item["anchor_id"]] = item
        return sorted(
            by_id.values(),
            key=lambda item: (
                item["source_horizon"],
                item["metric_key"],
                item["anchor_id"],
            ),
        )

    @staticmethod
    def _excluded_reason(kind: str) -> str | None:
        return {
            "GATE_CENSORED": "GATE_CENSORED_NOT_CANDIDATE_SUPPORT",
            "INVALID_POSITIVE": "INVALID_POSITIVE_EXCLUDED",
            "PENDING_UNREAD": "PENDING_UNREAD_NOT_NEGATIVE_ANCHOR",
            "SHORT_UNRESOLVED": "SHORT_UNRESOLVED_NOT_ZERO_OUTPUT",
        }.get(kind)

    @classmethod
    def _decision(
        cls,
        trigger: dict[str, Any] | None,
        anchors: list[dict[str, Any]],
    ) -> dict[str, Any]:
        usable: list[dict[str, Any]] = []
        excluded: list[dict[str, Any]] = []
        contradictions: list[dict[str, Any]] = []
        for anchor in anchors:
            reason = cls._excluded_reason(anchor["anchor_kind"])
            if reason is not None:
                excluded.append(
                    {
                        "anchor_id": anchor["anchor_id"],
                        "anchor_kind": anchor["anchor_kind"],
                        "reason": reason,
                    }
                )
            elif anchor["anchor_kind"] == "CONTRADICTORY":
                contradictions.append(anchor)
            elif anchor["anchor_kind"] in USABLE_ANCHOR_KINDS:
                usable.append(anchor)

        live_basis = bool(
            (trigger and trigger["runtime_eligible"])
            or any(item["runtime_eligible"] for item in usable)
            or any(item["runtime_eligible"] for item in contradictions)
        )
        if trigger is None:
            result_state = "UNKNOWN_MISSING_CANDIDATE_TRIGGER"
            status = "UNKNOWN_NO_DATA"
            staged = False
        elif not anchors:
            result_state = "UNKNOWN_NO_ANCHOR_HISTORY"
            status = "UNKNOWN_NO_DATA"
            staged = False
        elif not usable and not contradictions:
            result_state = "CANDIDATE_NOT_STAGED_NO_USABLE_ANCHOR"
            status = "NO_CANDIDATE_SUPPORT"
            staged = False
        elif contradictions:
            result_state = "CANDIDATE_STAGED_REVIEW_REQUIRED"
            status = "REVIEW_REQUIRED"
            staged = True
        elif not live_basis:
            result_state = "HISTORICAL_CANDIDATE_STAGED_PENDING_REPLAY"
            status = "STAGED_HISTORICAL"
            staged = True
        else:
            result_state = "CANDIDATE_STAGED_PENDING_REPLAY_VALIDATION"
            status = "STAGED_PENDING_VALIDATION"
            staged = True

        return {
            "result_state": result_state,
            "status": status,
            "candidate_staged": staged,
            "usable_anchors": usable,
            "excluded_anchors": excluded,
            "contradictory_anchors": contradictions,
            "historical_anchor_count": len(
                [item for item in anchors if not item["runtime_eligible"]]
            ),
            "live_basis_present": live_basis,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-197",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": "GE_Calibration_State.json",
            "work_type": "CALIBRATION",
            "owner": "Calibration/Candidate Manager",
            "foundation_transactions": [10],
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "output_source_tier": "tier3",
            "candidate_stage_precedes_replay_validation": True,
            "candidate_stage_precedes_promotion": True,
            "growth_engine_may_stage_candidate_updates": True,
            "growth_engine_may_promote_without_replay_validation": False,
            "candidate_stage_is_validation": False,
            "candidate_stage_is_promotion": False,
            "candidate_stage_is_live_wall_motion": False,
            "candidate_stage_is_threshold_motion": False,
            "candidate_stage_is_permission": False,
            "candidate_stage_implies_hidden_state": False,
            "candidate_stage_implies_selection": False,
            "candidate_stage_implies_enactment": False,
            "candidate_stage_implies_consent": False,
            "excluded_anchor_becomes_support": False,
            "pending_unread_becomes_nonoccurrence": False,
            "short_unresolved_becomes_zero_output": False,
            "contradictions_preserved": True,
            "historical_candidate_self_promotes_live": False,
            "derived_output_can_upgrade_source_tier": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_center": False,
            "evaluation_mutates_thresholds": False,
            "evaluation_mutates_calibration_overlay": False,
            "evaluation_promotes_calibration_profile": False,
            "evaluation_performs_historical_replay": False,
            "cap_137_freeze_policy_implemented_here": False,
            "cap_138_center_hold_implemented_here": False,
            "cap_139_confidence_strengthening_implemented_here": False,
            "cap_196_residual_tracking_implemented_here": False,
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
        item["candidate_staged"] = bool(item["candidate_staged"])
        item["trigger"] = json.loads(item.pop("trigger_json"))
        item["proposal"] = json.loads(item.pop("proposal_json"))
        item["anchor_history"] = json.loads(
            item.pop("anchor_history_json")
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Calibration/Candidate Manager"
        item["source_evidence_mutated"] = False
        item["wall_mutated"] = False
        item["center_mutated"] = False
        item["thresholds_mutated"] = False
        item["historical_replay_performed"] = False
        item["profile_promoted"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        source_lineage_id: str,
        candidate_key: str,
        trigger: dict[str, Any] | None,
        proposal: dict[str, Any],
        anchor_history: list[dict[str, Any]],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        source_lineage_id = self._clean(source_lineage_id, 300)
        candidate_key = self._clean(candidate_key, 300)
        if not relation_id or not source_lineage_id or not candidate_key:
            raise ValueError(
                ERROR
                + ": relation_id, source_lineage_id, and candidate_key are required"
            )

        lineage = self._load_lineage(
            relation_id=relation_id,
            source_lineage_id=source_lineage_id,
        )
        normalized_trigger = self._normalize_trigger(trigger)
        normalized_proposal = self._normalize_proposal(proposal)
        anchors = self._normalize_history(anchor_history)
        decision = self._decision(normalized_trigger, anchors)
        metadata = self._metadata()
        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "candidate_staged": decision["candidate_staged"],
            "usable_anchor_ids": [
                item["anchor_id"] for item in decision["usable_anchors"]
            ],
            "excluded_anchors": decision["excluded_anchors"],
            "contradictory_anchor_ids": [
                item["anchor_id"]
                for item in decision["contradictory_anchors"]
            ],
            "live_basis_present": decision["live_basis_present"],
            "replay_validation_required": bool(
                decision["candidate_staged"]
            ),
            "replay_validation_performed": False,
            "negative_control_validation_performed": False,
            "promotion_performed": False,
            "previous_validated_calibration_remains_controlling": True,
            "wall_motion_performed": False,
            "center_motion_performed": False,
            "threshold_motion_performed": False,
        }
        source_manifest = {
            "calibration_lineage": lineage,
            "candidate_key": candidate_key,
            "trigger": normalized_trigger,
            "proposal": normalized_proposal,
            "anchor_history": anchors,
            "source_contract": {
                "lifecycle": [
                    "STAGE_CANDIDATE",
                    "HISTORICAL_REPLAY_VALIDATE",
                    "PROMOTE_NEW_VERSION",
                ],
                "stage_can_occur_while_calibration_frozen": True,
                "stage_is_not_validation": True,
                "stage_is_not_promotion": True,
                "never_overwrite_previous_version": True,
                "promote_only_after_validation": True,
                "new_source_required_for_material_motion_unless_model_bug_correction": True,
                "growth_engine_may_stage_candidate_updates": True,
                "growth_engine_may_promote_without_replay_validation": False,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM calibration_candidate_staging_evaluations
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

        evaluation_id = "rel-cal-candidate-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO calibration_candidate_staging_evaluations(
                    evaluation_id,relation_id,source_lineage_id,
                    source_version,semantic_schema,source_horizon,
                    candidate_key,result_state,status,candidate_staged,
                    usable_anchor_count,excluded_anchor_count,
                    contradiction_anchor_count,historical_anchor_count,
                    trigger_json,proposal_json,anchor_history_json,
                    result_json,source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    source_lineage_id,
                    lineage["version"],
                    lineage["semantic_schema"],
                    lineage["source_horizon"],
                    candidate_key,
                    decision["result_state"],
                    decision["status"],
                    int(decision["candidate_staged"]),
                    len(decision["usable_anchors"]),
                    len(decision["excluded_anchors"]),
                    len(decision["contradictory_anchors"]),
                    decision["historical_anchor_count"],
                    _json(normalized_trigger),
                    _json(normalized_proposal),
                    _json(anchors),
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
                SELECT * FROM calibration_candidate_staging_evaluations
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
        with self.store.connect() as con:
            if candidate_key:
                rows = con.execute(
                    """
                    SELECT * FROM calibration_candidate_staging_evaluations
                    WHERE relation_id=? AND candidate_key=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (
                        relation_id,
                        self._clean(candidate_key, 300),
                        limit,
                    ),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT * FROM calibration_candidate_staging_evaluations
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
                SELECT * FROM calibration_candidate_staging_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        errors: list[str] = []
        manifest = item["source_manifest"]
        lineage = manifest.get("calibration_lineage")
        trigger = manifest.get("trigger")
        proposal = manifest.get("proposal")
        anchors = manifest.get("anchor_history")
        candidate_key = manifest.get("candidate_key")
        contract = manifest.get("source_contract")

        if not isinstance(lineage, dict):
            errors.append("calibration_lineage_not_object")
            lineage = {}
        if trigger is not None and not isinstance(trigger, dict):
            errors.append("trigger_not_object")
            trigger = None
        if not isinstance(proposal, dict):
            errors.append("proposal_not_object")
            proposal = {}
        if not isinstance(anchors, list):
            errors.append("anchor_history_not_list")
            anchors = []
        if not isinstance(contract, dict):
            errors.append("source_contract_not_object")
            contract = {}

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
        if candidate_key != item["candidate_key"]:
            errors.append("candidate_key_mismatch")
        if trigger != item["trigger"]:
            errors.append("trigger_mismatch")
        if proposal != item["proposal"]:
            errors.append("proposal_mismatch")
        if anchors != item["anchor_history"]:
            errors.append("anchor_history_mismatch")

        expected = self._decision(trigger, anchors)
        expected_result = {
            "result_state": expected["result_state"],
            "status": expected["status"],
            "candidate_staged": expected["candidate_staged"],
            "usable_anchor_ids": [
                value["anchor_id"] for value in expected["usable_anchors"]
            ],
            "excluded_anchors": expected["excluded_anchors"],
            "contradictory_anchor_ids": [
                value["anchor_id"]
                for value in expected["contradictory_anchors"]
            ],
            "live_basis_present": expected["live_basis_present"],
            "replay_validation_required": bool(
                expected["candidate_staged"]
            ),
            "replay_validation_performed": False,
            "negative_control_validation_performed": False,
            "promotion_performed": False,
            "previous_validated_calibration_remains_controlling": True,
            "wall_motion_performed": False,
            "center_motion_performed": False,
            "threshold_motion_performed": False,
        }
        if expected_result != item["result"]:
            errors.append("result_payload_mismatch")
        if expected["result_state"] != item["result_state"]:
            errors.append("result_state_mismatch")
        if expected["status"] != item["status"]:
            errors.append("status_mismatch")
        if expected["candidate_staged"] != item["candidate_staged"]:
            errors.append("candidate_staged_mismatch")
        counts = {
            "usable_anchor_count": len(expected["usable_anchors"]),
            "excluded_anchor_count": len(expected["excluded_anchors"]),
            "contradiction_anchor_count": len(
                expected["contradictory_anchors"]
            ),
            "historical_anchor_count": expected["historical_anchor_count"],
        }
        for key, value in counts.items():
            if value != item[key]:
                errors.append(key + "_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        if not contract.get("stage_is_not_promotion"):
            errors.append("stage_promotion_separation_missing")
        if not contract.get(
            "growth_engine_may_promote_without_replay_validation"
        ) is False:
            errors.append("replay_gate_contract_mismatch")

        expected_hash = self._source_hash(manifest, expected_result)
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            expected_hash,
            self._metadata(),
        )
        if expected_fingerprint != item["evaluation_fingerprint"]:
            errors.append("evaluation_fingerprint_mismatch")

        return {
            "ok": not errors,
            "evaluation_id": evaluation_id,
            "schema": SCHEMA,
            "errors": errors,
        }
