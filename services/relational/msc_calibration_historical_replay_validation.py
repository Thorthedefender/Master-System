"""CAP-198 Learning Thor historical replay validation.

Learning Thor calibration candidates are not promotable merely because they were
staged. A candidate must be replayed against versioned historical fixtures and
negative controls, while preserving the source horizon that was actually
available to the validator. Late-recovered evidence may be stored for later
reanalysis but cannot leak backward into an earlier replay horizon.

This engine validates a CAP-197 staged candidate. Passing validation makes the
candidate eligible for the later CAP-199 append-only promotion transaction; it
never promotes, overwrites, or mutates the controlling calibration itself.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-CALIBRATION-HISTORICAL-REPLAY-VALIDATION-1.0"
ERROR = "MSC-RC-CALIBRATION-HISTORICAL-REPLAY-001"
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
VALID_OUTCOMES = {"PASS", "FAIL", "UNKNOWN"}
REQUIRED_REPLAY_CHECKS = (
    "LOW_COST_REACHABILITY",
    "COST_ORDERING",
    "DYADIC_NEGATIVE_CONTROL",
    "CURRENT_OBSERVED_REACHABILITY",
    "GATE_CENSOR_PRESERVATION",
    "INVALID_POSITIVE_EXCLUSION",
)
REQUIRED_PROMOTION_CHECKS = (
    "CURRENT_SEMANTIC_SCHEMA_RESOLVED",
    "LATEST_TIMELINE_USED",
    "PRE_ACTION_RECONSTRUCTION_PASSED",
    "NO_CIRCULAR_ANCHOR",
    "INVALID_POSITIVE_ANCHORS_EXCLUDED",
    "MONOTONICITY_CONTEXT_CHECK",
    "NO_MATERIAL_FRONTIER_CONFLICT",
)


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


class CalibrationHistoricalReplayValidationEngine:
    """Validate a staged calibration candidate against historical replay."""

    def __init__(self, store: Any, candidate_staging: Any) -> None:
        self.store = store
        self.candidate_staging = candidate_staging
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS calibration_historical_replay_validations (
                    validation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    candidate_evaluation_id TEXT NOT NULL,
                    candidate_key TEXT NOT NULL,
                    source_lineage_id TEXT NOT NULL,
                    replay_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    historical_replay_passed INTEGER NOT NULL,
                    promotion_eligible INTEGER NOT NULL,
                    live_promotion_eligible INTEGER NOT NULL,
                    included_fixture_count INTEGER NOT NULL,
                    late_fixture_count INTEGER NOT NULL,
                    future_fixture_count INTEGER NOT NULL,
                    failed_check_count INTEGER NOT NULL,
                    unknown_check_count INTEGER NOT NULL,
                    missing_required_check_count INTEGER NOT NULL,
                    candidate_json TEXT NOT NULL,
                    replay_fixtures_json TEXT NOT NULL,
                    promotion_checks_json TEXT NOT NULL,
                    backcheck_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    validation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_calibration_replay_validation
                    ON calibration_historical_replay_validations(
                        relation_id,candidate_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _parse_timestamp(cls, value: Any, field: str) -> tuple[str, datetime]:
        text = cls._clean(value, 120)
        if not text:
            raise ValueError(ERROR + f": {field} is required")
        parse_value = text[:-1] + "+00:00" if text.endswith("Z") else text
        try:
            parsed = datetime.fromisoformat(parse_value)
        except ValueError as exc:
            raise ValueError(
                ERROR + f": {field} must be ISO-8601"
            ) from exc
        if parsed.tzinfo is None:
            raise ValueError(
                ERROR + f": {field} must include timezone offset"
            )
        return text, parsed.astimezone(timezone.utc)

    def _load_candidate(
        self,
        *,
        relation_id: str,
        candidate_evaluation_id: str,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        verification = self.candidate_staging.verify_evaluation(
            candidate_evaluation_id
        )
        if not verification.get("ok"):
            raise ValueError(
                ERROR + ": staged candidate failed integrity verification"
            )
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM calibration_candidate_staging_evaluations
                WHERE evaluation_id=? AND relation_id=?
                """,
                (candidate_evaluation_id, relation_id),
            ).fetchone()
        if row is None:
            raise ValueError(
                ERROR + ": candidate staging evaluation does not belong to relation"
            )
        item = dict(row)
        if not bool(item["candidate_staged"]):
            raise ValueError(
                ERROR + ": candidate staging evaluation did not stage a candidate"
            )
        try:
            trigger = json.loads(item["trigger_json"])
            proposal = json.loads(item["proposal_json"])
            anchors = json.loads(item["anchor_history_json"])
            result = json.loads(item["result_json"])
            manifest = json.loads(item["source_manifest_json"])
        except Exception as exc:
            raise ValueError(
                ERROR + ": candidate staging payload is invalid"
            ) from exc
        return {
            "evaluation_id": item["evaluation_id"],
            "relation_id": item["relation_id"],
            "source_lineage_id": item["source_lineage_id"],
            "source_version": item["source_version"],
            "semantic_schema": item["semantic_schema"],
            "source_horizon": item["source_horizon"],
            "candidate_key": item["candidate_key"],
            "result_state": item["result_state"],
            "status": item["status"],
            "candidate_staged": True,
            "trigger": trigger,
            "proposal": proposal,
            "anchor_history": anchors,
            "staging_result": result,
            "source_manifest": manifest,
            "source_manifest_sha256": item["source_manifest_sha256"],
            "evaluation_fingerprint": item["evaluation_fingerprint"],
        }

    @classmethod
    def _normalize_fixture(
        cls,
        value: Any,
        index: int,
    ) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError(
                ERROR + f": replay fixture {index} must be an object"
            )
        fixture_id = cls._clean(value.get("fixture_id"), 300)
        check_type = cls._clean(value.get("check_type"), 100).upper()
        outcome = cls._clean(value.get("outcome"), 30).upper()
        source_ref = cls._clean(value.get("source_ref"), 2000)
        source_horizon = cls._clean(value.get("source_horizon"), 120)
        source_tier = cls._clean(value.get("source_tier"), 30).lower()
        reason = cls._clean(value.get("reason"), 4000)
        event_text, event_utc = cls._parse_timestamp(
            value.get("event_time"),
            f"replay fixture {index} event_time",
        )
        available_text, available_utc = cls._parse_timestamp(
            value.get("available_to_engine_at"),
            f"replay fixture {index} available_to_engine_at",
        )
        if (
            not fixture_id
            or not check_type
            or not source_ref
            or not source_horizon
            or not reason
        ):
            raise ValueError(
                ERROR
                + f": replay fixture {index} identity/check/provenance/reason are required"
            )
        if check_type not in REQUIRED_REPLAY_CHECKS:
            raise ValueError(
                ERROR + f": replay fixture {index} check_type is unsupported"
            )
        if outcome not in VALID_OUTCOMES:
            raise ValueError(
                ERROR + f": replay fixture {index} outcome is unsupported"
            )
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(
                ERROR + f": replay fixture {index} source_tier is unsupported"
            )
        return {
            "fixture_id": fixture_id,
            "check_type": check_type,
            "outcome": outcome,
            "reason": reason,
            "source_ref": source_ref,
            "source_horizon": source_horizon,
            "source_tier": source_tier,
            "event_time": event_text,
            "available_to_engine_at": available_text,
            "event_time_utc": event_utc.isoformat(),
            "available_to_engine_at_utc": available_utc.isoformat(),
            "expected": _json_copy(
                value.get("expected"),
                f"replay fixture {index} expected",
            ),
            "observed": _json_copy(
                value.get("observed"),
                f"replay fixture {index} observed",
            ),
        }

    @classmethod
    def _normalize_fixtures(cls, value: Any) -> list[dict[str, Any]]:
        if value is None:
            value = []
        if not isinstance(value, list):
            raise ValueError(ERROR + ": replay_fixtures must be a list")
        by_id: dict[str, dict[str, Any]] = {}
        for index, raw in enumerate(value, start=1):
            item = cls._normalize_fixture(raw, index)
            prior = by_id.get(item["fixture_id"])
            if prior is not None:
                if prior != item:
                    raise ValueError(
                        ERROR + ": conflicting duplicate fixture_id"
                    )
                continue
            by_id[item["fixture_id"]] = item
        return sorted(
            by_id.values(),
            key=lambda item: (
                item["event_time_utc"],
                item["check_type"],
                item["fixture_id"],
            ),
        )

    @classmethod
    def _normalize_promotion_checks(
        cls,
        value: Any,
    ) -> list[dict[str, str]]:
        if value is None:
            value = []
        if not isinstance(value, list):
            raise ValueError(ERROR + ": promotion_checks must be a list")
        by_id: dict[str, dict[str, str]] = {}
        for index, raw in enumerate(value, start=1):
            if not isinstance(raw, dict):
                raise ValueError(
                    ERROR + f": promotion check {index} must be an object"
                )
            check_id = cls._clean(raw.get("check_id"), 120).upper()
            outcome = cls._clean(raw.get("outcome"), 30).upper()
            reason = cls._clean(raw.get("reason"), 4000)
            if check_id not in REQUIRED_PROMOTION_CHECKS:
                raise ValueError(
                    ERROR + f": promotion check {index} check_id is unsupported"
                )
            if outcome not in VALID_OUTCOMES:
                raise ValueError(
                    ERROR + f": promotion check {index} outcome is unsupported"
                )
            if not reason:
                raise ValueError(
                    ERROR + f": promotion check {index} reason is required"
                )
            item = {
                "check_id": check_id,
                "outcome": outcome,
                "reason": reason,
            }
            prior = by_id.get(check_id)
            if prior is not None and prior != item:
                raise ValueError(
                    ERROR + ": conflicting duplicate promotion check"
                )
            by_id[check_id] = item
        return [
            by_id[key]
            for key in REQUIRED_PROMOTION_CHECKS
            if key in by_id
        ]

    @classmethod
    def _normalize_backcheck(cls, value: Any) -> dict[str, Any] | None:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": backcheck must be an object")
        drift = value.get("threshold_drift_magnitude")
        overlap = value.get("anchor_set_overlap")
        if isinstance(drift, bool):
            raise ValueError(
                ERROR + ": threshold_drift_magnitude must be numeric or null"
            )
        if drift is not None:
            try:
                drift = float(drift)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    ERROR + ": threshold_drift_magnitude must be numeric or null"
                ) from exc
            if not math.isfinite(drift) or drift < 0:
                raise ValueError(
                    ERROR
                    + ": threshold_drift_magnitude must be finite and nonnegative"
                )
        if isinstance(overlap, bool):
            raise ValueError(
                ERROR + ": anchor_set_overlap must be numeric or null"
            )
        if overlap is not None:
            try:
                overlap = float(overlap)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    ERROR + ": anchor_set_overlap must be numeric or null"
                ) from exc
            if not math.isfinite(overlap) or not 0 <= overlap <= 1:
                raise ValueError(
                    ERROR + ": anchor_set_overlap must be within 0..1"
                )
        return {
            "threshold_drift_magnitude": drift,
            "confidence_change": cls._clean(
                value.get("confidence_change"),
                1000,
            ) or None,
            "anchor_set_overlap": overlap,
            "replay_error_change": cls._clean(
                value.get("replay_error_change"),
                1000,
            ) or None,
            "current_frontier_effect": cls._clean(
                value.get("current_frontier_effect"),
                2000,
            ) or None,
            "reason": cls._clean(value.get("reason"), 4000) or None,
        }

    @staticmethod
    def _backcheck_complete(backcheck: dict[str, Any] | None) -> bool:
        if backcheck is None:
            return False
        return all(
            (
                backcheck["threshold_drift_magnitude"] is not None,
                backcheck["confidence_change"] is not None,
                backcheck["anchor_set_overlap"] is not None,
                backcheck["replay_error_change"] is not None,
                backcheck["current_frontier_effect"] is not None,
                backcheck["reason"] is not None,
            )
        )

    @classmethod
    def _adjudicate(
        cls,
        *,
        candidate: dict[str, Any],
        replay_horizon_utc: datetime,
        fixtures: list[dict[str, Any]],
        promotion_checks: list[dict[str, str]],
        backcheck: dict[str, Any] | None,
    ) -> dict[str, Any]:
        included: list[dict[str, Any]] = []
        late: list[dict[str, Any]] = []
        future: list[dict[str, Any]] = []

        for fixture in fixtures:
            event_utc = datetime.fromisoformat(fixture["event_time_utc"])
            available_utc = datetime.fromisoformat(
                fixture["available_to_engine_at_utc"]
            )
            if event_utc > replay_horizon_utc:
                future.append(
                    {
                        "fixture_id": fixture["fixture_id"],
                        "check_type": fixture["check_type"],
                        "reason": "EVENT_AFTER_REPLAY_HORIZON",
                    }
                )
                continue
            if available_utc > replay_horizon_utc:
                late.append(
                    {
                        "fixture_id": fixture["fixture_id"],
                        "check_type": fixture["check_type"],
                        "reason": "AVAILABLE_AFTER_REPLAY_HORIZON",
                    }
                )
                continue
            included.append(fixture)

        by_check: dict[str, list[dict[str, Any]]] = {
            key: [] for key in REQUIRED_REPLAY_CHECKS
        }
        for fixture in included:
            by_check[fixture["check_type"]].append(fixture)

        replay_check_results: list[dict[str, Any]] = []
        failed_replay_checks: list[str] = []
        unknown_replay_checks: list[str] = []
        missing_replay_checks: list[str] = []
        for check_type in REQUIRED_REPLAY_CHECKS:
            items = by_check[check_type]
            outcomes = [item["outcome"] for item in items]
            if not items:
                state = "MISSING"
                missing_replay_checks.append(check_type)
            elif "FAIL" in outcomes:
                state = "FAIL"
                failed_replay_checks.append(check_type)
            elif "UNKNOWN" in outcomes:
                state = "UNKNOWN"
                unknown_replay_checks.append(check_type)
            else:
                state = "PASS"
            replay_check_results.append(
                {
                    "check_type": check_type,
                    "state": state,
                    "fixture_ids": [
                        item["fixture_id"] for item in items
                    ],
                }
            )

        promotion_by_id = {
            item["check_id"]: item for item in promotion_checks
        }
        promotion_check_results: list[dict[str, Any]] = []
        failed_promotion_checks: list[str] = []
        unknown_promotion_checks: list[str] = []
        missing_promotion_checks: list[str] = []
        for check_id in REQUIRED_PROMOTION_CHECKS:
            item = promotion_by_id.get(check_id)
            if item is None:
                state = "MISSING"
                missing_promotion_checks.append(check_id)
                reason = None
            else:
                state = item["outcome"]
                reason = item["reason"]
                if state == "FAIL":
                    failed_promotion_checks.append(check_id)
                elif state == "UNKNOWN":
                    unknown_promotion_checks.append(check_id)
            promotion_check_results.append(
                {
                    "check_id": check_id,
                    "state": state,
                    "reason": reason,
                }
            )

        hard_fail = bool(
            failed_replay_checks or failed_promotion_checks
        )
        incomplete = bool(
            unknown_replay_checks
            or missing_replay_checks
            or unknown_promotion_checks
            or missing_promotion_checks
            or not cls._backcheck_complete(backcheck)
        )
        replay_passed = not (
            failed_replay_checks
            or unknown_replay_checks
            or missing_replay_checks
        )

        negative_control_passed = any(
            item["check_type"] == "DYADIC_NEGATIVE_CONTROL"
            and item["state"] == "PASS"
            for item in replay_check_results
        )
        candidate_historical_only = (
            candidate.get("status") == "STAGED_HISTORICAL"
        )
        if hard_fail:
            result_state = "CANDIDATE_HISTORICAL_REPLAY_FAILED"
            status = "FAILED_VALIDATION"
            promotion_eligible = False
            live_promotion_eligible = False
        elif incomplete:
            result_state = "CANDIDATE_REPLAY_REVIEW_REQUIRED"
            status = "REVIEW_REQUIRED"
            promotion_eligible = False
            live_promotion_eligible = False
        elif candidate_historical_only:
            result_state = (
                "HISTORICAL_CANDIDATE_VALIDATED_ELIGIBLE_FOR_VERSIONED_PROMOTION"
            )
            status = "VALIDATED_HISTORICAL"
            promotion_eligible = True
            live_promotion_eligible = False
        else:
            result_state = "CANDIDATE_REPLAY_VALIDATED_ELIGIBLE_FOR_PROMOTION"
            status = "VALIDATED"
            promotion_eligible = True
            live_promotion_eligible = True

        return {
            "result_state": result_state,
            "status": status,
            "historical_replay_passed": replay_passed,
            "promotion_eligible": promotion_eligible,
            "live_promotion_eligible": live_promotion_eligible,
            "included_fixtures": included,
            "late_fixtures": late,
            "future_fixtures": future,
            "replay_check_results": replay_check_results,
            "promotion_check_results": promotion_check_results,
            "failed_replay_checks": failed_replay_checks,
            "unknown_replay_checks": unknown_replay_checks,
            "missing_replay_checks": missing_replay_checks,
            "failed_promotion_checks": failed_promotion_checks,
            "unknown_promotion_checks": unknown_promotion_checks,
            "missing_promotion_checks": missing_promotion_checks,
            "backcheck_complete": cls._backcheck_complete(backcheck),
            "negative_control_validation_passed": negative_control_passed,
            "candidate_historical_only": candidate_historical_only,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-198",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": "GE_Calibration_State.json",
            "work_type": "CALIBRATION/ACCEPTANCE",
            "owner": "Calibration/Validator",
            "foundation_transactions": [10],
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "output_source_tier": "tier3",
            "late_source_and_partial_horizons_remain_versioned": True,
            "hindsight_contamination_allowed": False,
            "replay_failure_falls_back_to_previous_validated_calibration": True,
            "validation_is_promotion": False,
            "historical_validation_self_promotes_live": False,
            "simulation_output_becomes_source_evidence": False,
            "calibration_confidence_becomes_relationship_probability": False,
            "derived_output_can_upgrade_source_tier": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_center": False,
            "evaluation_mutates_thresholds": False,
            "evaluation_mutates_calibration_overlay": False,
            "evaluation_promotes_calibration_profile": False,
            "cap_137_freeze_policy_implemented_here": False,
            "cap_138_center_hold_implemented_here": False,
            "cap_139_confidence_strengthening_implemented_here": False,
            "cap_196_residual_tracking_implemented_here": False,
            "cap_197_candidate_staging_implemented_here": False,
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
        for key in (
            "historical_replay_passed",
            "promotion_eligible",
            "live_promotion_eligible",
        ):
            item[key] = bool(item[key])
        item["candidate"] = json.loads(item.pop("candidate_json"))
        item["replay_fixtures"] = json.loads(
            item.pop("replay_fixtures_json")
        )
        item["promotion_checks"] = json.loads(
            item.pop("promotion_checks_json")
        )
        item["backcheck"] = json.loads(item.pop("backcheck_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Calibration/Validator"
        item["source_evidence_mutated"] = False
        item["wall_mutated"] = False
        item["center_mutated"] = False
        item["thresholds_mutated"] = False
        item["profile_promoted"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        candidate_evaluation_id: str,
        replay_horizon: str,
        replay_fixtures: list[dict[str, Any]],
        promotion_checks: list[dict[str, Any]],
        backcheck: dict[str, Any] | None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        candidate_evaluation_id = self._clean(
            candidate_evaluation_id,
            300,
        )
        if not relation_id or not candidate_evaluation_id:
            raise ValueError(
                ERROR
                + ": relation_id and candidate_evaluation_id are required"
            )

        replay_horizon_text, replay_horizon_utc = self._parse_timestamp(
            replay_horizon,
            "replay_horizon",
        )
        candidate = self._load_candidate(
            relation_id=relation_id,
            candidate_evaluation_id=candidate_evaluation_id,
        )
        fixtures = self._normalize_fixtures(replay_fixtures)
        checks = self._normalize_promotion_checks(promotion_checks)
        normalized_backcheck = self._normalize_backcheck(backcheck)
        decision = self._adjudicate(
            candidate=candidate,
            replay_horizon_utc=replay_horizon_utc,
            fixtures=fixtures,
            promotion_checks=checks,
            backcheck=normalized_backcheck,
        )
        metadata = self._metadata()
        result = {
            "result_state": decision["result_state"],
            "status": decision["status"],
            "historical_replay_passed": decision[
                "historical_replay_passed"
            ],
            "promotion_eligible": decision["promotion_eligible"],
            "live_promotion_eligible": decision[
                "live_promotion_eligible"
            ],
            "replay_check_results": decision["replay_check_results"],
            "promotion_check_results": decision[
                "promotion_check_results"
            ],
            "late_fixtures": decision["late_fixtures"],
            "future_fixtures": decision["future_fixtures"],
            "backcheck_complete": decision["backcheck_complete"],
            "negative_control_validation_passed": decision[
                "negative_control_validation_passed"
            ],
            "candidate_historical_only": decision[
                "candidate_historical_only"
            ],
            "previous_validated_calibration_remains_controlling": True,
            "fallback_to_previous_validated_on_failure": (
                decision["status"] == "FAILED_VALIDATION"
            ),
            "promotion_performed": False,
            "wall_motion_performed": False,
            "center_motion_performed": False,
            "threshold_motion_performed": False,
            "source_observation_created": False,
        }
        source_manifest = {
            "candidate": candidate,
            "replay_horizon": replay_horizon_text,
            "replay_horizon_utc": replay_horizon_utc.isoformat(),
            "replay_fixtures": fixtures,
            "included_fixture_ids": [
                item["fixture_id"]
                for item in decision["included_fixtures"]
            ],
            "promotion_checks": checks,
            "backcheck": normalized_backcheck,
            "source_contract": {
                "required_replay_checks": list(REQUIRED_REPLAY_CHECKS),
                "required_promotion_checks": list(
                    REQUIRED_PROMOTION_CHECKS
                ),
                "late_source_can_rewrite_prior_replay_result": False,
                "future_event_can_enter_prior_replay_horizon": False,
                "historical_replay_must_pass_before_promotion": True,
                "negative_controls_required_before_promotion": True,
                "failed_validation_promotes_candidate": False,
                "validated_candidate_is_promoted_here": False,
                "previous_validated_calibration_remains_controlling": True,
            },
        }
        source_hash = self._source_hash(source_manifest, result)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM calibration_historical_replay_validations
                WHERE validation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_validation(item["validation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing validation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        validation_id = "rel-cal-replay-" + uuid.uuid4().hex
        failed_count = (
            len(decision["failed_replay_checks"])
            + len(decision["failed_promotion_checks"])
        )
        unknown_count = (
            len(decision["unknown_replay_checks"])
            + len(decision["unknown_promotion_checks"])
        )
        missing_count = (
            len(decision["missing_replay_checks"])
            + len(decision["missing_promotion_checks"])
        )
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO calibration_historical_replay_validations(
                    validation_id,relation_id,candidate_evaluation_id,
                    candidate_key,source_lineage_id,replay_horizon,
                    result_state,status,historical_replay_passed,
                    promotion_eligible,live_promotion_eligible,
                    included_fixture_count,late_fixture_count,
                    future_fixture_count,failed_check_count,
                    unknown_check_count,missing_required_check_count,
                    candidate_json,replay_fixtures_json,
                    promotion_checks_json,backcheck_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    validation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    validation_id,
                    relation_id,
                    candidate_evaluation_id,
                    candidate["candidate_key"],
                    candidate["source_lineage_id"],
                    replay_horizon_text,
                    decision["result_state"],
                    decision["status"],
                    int(decision["historical_replay_passed"]),
                    int(decision["promotion_eligible"]),
                    int(decision["live_promotion_eligible"]),
                    len(decision["included_fixtures"]),
                    len(decision["late_fixtures"]),
                    len(decision["future_fixtures"]),
                    failed_count,
                    unknown_count,
                    missing_count,
                    _json(candidate),
                    _json(fixtures),
                    _json(checks),
                    _json(normalized_backcheck),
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
                SELECT * FROM calibration_historical_replay_validations
                WHERE validation_id=?
                """,
                (validation_id,),
            ).fetchone()
        item = self._item(row)
        item["verification"] = self.verify_validation(validation_id)
        item["deduplicated"] = False
        return item

    def list_validations(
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
                    SELECT * FROM calibration_historical_replay_validations
                    WHERE relation_id=? AND candidate_key=?
                    ORDER BY created_at DESC,validation_id DESC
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
                    SELECT * FROM calibration_historical_replay_validations
                    WHERE relation_id=?
                    ORDER BY created_at DESC,validation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, limit),
                ).fetchall()
        return [self._item(row) for row in rows]

    def verify_validation(self, validation_id: str) -> dict[str, Any]:
        validation_id = self._clean(validation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM calibration_historical_replay_validations
                WHERE validation_id=?
                """,
                (validation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(validation_id)

        item = self._item(row)
        errors: list[str] = []
        manifest = item["source_manifest"]
        candidate = manifest.get("candidate")
        fixtures = manifest.get("replay_fixtures")
        checks = manifest.get("promotion_checks")
        backcheck = manifest.get("backcheck")
        contract = manifest.get("source_contract")
        replay_horizon_utc_text = manifest.get("replay_horizon_utc")

        if not isinstance(candidate, dict):
            errors.append("candidate_not_object")
            candidate = {}
        if not isinstance(fixtures, list):
            errors.append("replay_fixtures_not_list")
            fixtures = []
        if not isinstance(checks, list):
            errors.append("promotion_checks_not_list")
            checks = []
        if backcheck is not None and not isinstance(backcheck, dict):
            errors.append("backcheck_not_object")
            backcheck = None
        if not isinstance(contract, dict):
            errors.append("source_contract_not_object")
            contract = {}

        if candidate.get("evaluation_id") != item["candidate_evaluation_id"]:
            errors.append("candidate_evaluation_id_mismatch")
        if candidate.get("candidate_key") != item["candidate_key"]:
            errors.append("candidate_key_mismatch")
        if candidate.get("source_lineage_id") != item["source_lineage_id"]:
            errors.append("source_lineage_id_mismatch")
        if item["candidate"] != candidate:
            errors.append("candidate_payload_mismatch")
        if item["replay_fixtures"] != fixtures:
            errors.append("replay_fixtures_mismatch")
        if item["promotion_checks"] != checks:
            errors.append("promotion_checks_mismatch")
        if item["backcheck"] != backcheck:
            errors.append("backcheck_mismatch")

        try:
            replay_horizon_utc = datetime.fromisoformat(
                str(replay_horizon_utc_text)
            )
        except ValueError:
            errors.append("replay_horizon_utc_invalid")
            replay_horizon_utc = datetime.min.replace(
                tzinfo=timezone.utc
            )

        expected = self._adjudicate(
            candidate=candidate,
            replay_horizon_utc=replay_horizon_utc,
            fixtures=fixtures,
            promotion_checks=checks,
            backcheck=backcheck,
        )
        expected_result = {
            "result_state": expected["result_state"],
            "status": expected["status"],
            "historical_replay_passed": expected[
                "historical_replay_passed"
            ],
            "promotion_eligible": expected["promotion_eligible"],
            "live_promotion_eligible": expected[
                "live_promotion_eligible"
            ],
            "replay_check_results": expected["replay_check_results"],
            "promotion_check_results": expected[
                "promotion_check_results"
            ],
            "late_fixtures": expected["late_fixtures"],
            "future_fixtures": expected["future_fixtures"],
            "backcheck_complete": expected["backcheck_complete"],
            "negative_control_validation_passed": expected[
                "negative_control_validation_passed"
            ],
            "candidate_historical_only": expected[
                "candidate_historical_only"
            ],
            "previous_validated_calibration_remains_controlling": True,
            "fallback_to_previous_validated_on_failure": (
                expected["status"] == "FAILED_VALIDATION"
            ),
            "promotion_performed": False,
            "wall_motion_performed": False,
            "center_motion_performed": False,
            "threshold_motion_performed": False,
            "source_observation_created": False,
        }
        if item["result"] != expected_result:
            errors.append("result_payload_mismatch")
        if item["result_state"] != expected["result_state"]:
            errors.append("result_state_mismatch")
        if item["status"] != expected["status"]:
            errors.append("status_mismatch")
        if item["historical_replay_passed"] != expected[
            "historical_replay_passed"
        ]:
            errors.append("historical_replay_passed_mismatch")
        if item["promotion_eligible"] != expected["promotion_eligible"]:
            errors.append("promotion_eligible_mismatch")
        if item["live_promotion_eligible"] != expected[
            "live_promotion_eligible"
        ]:
            errors.append("live_promotion_eligible_mismatch")

        counts = {
            "included_fixture_count": len(expected["included_fixtures"]),
            "late_fixture_count": len(expected["late_fixtures"]),
            "future_fixture_count": len(expected["future_fixtures"]),
            "failed_check_count": (
                len(expected["failed_replay_checks"])
                + len(expected["failed_promotion_checks"])
            ),
            "unknown_check_count": (
                len(expected["unknown_replay_checks"])
                + len(expected["unknown_promotion_checks"])
            ),
            "missing_required_check_count": (
                len(expected["missing_replay_checks"])
                + len(expected["missing_promotion_checks"])
            ),
        }
        for key, value in counts.items():
            if item[key] != value:
                errors.append(key + "_mismatch")

        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        if contract.get(
            "late_source_can_rewrite_prior_replay_result"
        ) is not False:
            errors.append("hindsight_firewall_missing")
        if contract.get(
            "validated_candidate_is_promoted_here"
        ) is not False:
            errors.append("promotion_separation_missing")

        expected_hash = self._source_hash(manifest, expected_result)
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            expected_hash,
            self._metadata(),
        )
        if expected_fingerprint != item["validation_fingerprint"]:
            errors.append("validation_fingerprint_mismatch")

        return {
            "ok": not errors,
            "validation_id": validation_id,
            "schema": SCHEMA,
            "errors": errors,
        }
