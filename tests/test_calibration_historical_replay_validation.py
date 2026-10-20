import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_calibration_candidate_staging import (
    REQUIRED_WRITE_RULES,
    CalibrationCandidateStagingEngine,
)
from services.relational.msc_calibration_historical_replay_validation import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    REQUIRED_PROMOTION_CHECKS,
    REQUIRED_REPLAY_CHECKS,
    SCHEMA,
    CalibrationHistoricalReplayValidationEngine,
)
from services.relational.msc_relational_calibration_registry import (
    RelationalCalibrationRegistry,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class CalibrationHistoricalReplayValidationEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = relation["relation_id"]
        self.registry = RelationalCalibrationRegistry(self.store)
        self.lineage = self.make_lineage()
        self.staging = CalibrationCandidateStagingEngine(self.store)
        self.engine = CalibrationHistoricalReplayValidationEngine(
            self.store,
            self.staging,
        )
        self.candidate = self.stage_candidate()

    def tearDown(self):
        self.temp.cleanup()

    def make_lineage(
        self,
        *,
        version="LT-RS-CAL-0.8",
        source_kind="learning_thor_calibration_state",
        source_status="VALIDATED_AND_PROMOTED",
        legacy_promoted=True,
        write_rules=None,
        relation_id=None,
        revision="a",
    ):
        return self.registry.register_source_calibration(
            relation_id=relation_id or self.relation_id,
            version=version,
            semantic_schema="LT-RS-ACTION-SEM-0.1",
            source_status=source_status,
            source_kind=source_kind,
            source_ref=f"calibration-{version}-{revision}",
            source_revision_id=revision * 64,
            source_horizon="2026-09-12T15:57:00-05:00",
            legacy_promoted=legacy_promoted,
            payload={
                "write_rules": (
                    dict(REQUIRED_WRITE_RULES)
                    if write_rules is None
                    else write_rules
                ),
                "legacy_promotion_is_source_lineage_only": True,
            },
        )

    @staticmethod
    def trigger(*, runtime_eligible=True):
        return {
            "trigger_kind": "RESIDUAL",
            "trigger_ref": "residual:sample-1",
            "source_ref": "timeline:packet-1",
            "source_horizon": "2026-09-15T15:43:00-05:00",
            "source_tier": "tier1",
            "runtime_eligible": runtime_eligible,
        }

    @staticmethod
    def proposal():
        return {
            "target_key": "R2-maintenance",
            "previous_state": {"center": 4.0, "confidence": "MEDIUM"},
            "candidate_state": {"center": 3.75, "confidence": "MEDIUM-HIGH"},
            "delta": {"center": -0.25},
            "reason": "new naturalistic residual/anchor requires replay",
            "material_motion_requested": True,
        }

    @staticmethod
    def anchor(*, runtime_eligible=True):
        return {
            "anchor_id": "anchor-1",
            "metric_key": "R2-maintenance",
            "anchor_kind": "OCCURRENCE",
            "source_ref": "timeline:anchor-1",
            "source_horizon": "2026-09-15T15:43:00-05:00",
            "source_tier": "tier1",
            "source_basis": "naturalistic calibration anchor",
            "runtime_eligible": runtime_eligible,
            "payload": {"pre_action_state": [1, 2, 3]},
        }

    def stage_candidate(
        self,
        *,
        candidate_key="candidate:R2-maintenance:v-next",
        runtime_eligible=True,
        anchors=None,
    ):
        return self.staging.evaluate(
            relation_id=self.relation_id,
            source_lineage_id=self.lineage["lineage_id"],
            candidate_key=candidate_key,
            trigger=self.trigger(runtime_eligible=runtime_eligible),
            proposal=self.proposal(),
            anchor_history=(
                [self.anchor(runtime_eligible=runtime_eligible)]
                if anchors is None
                else anchors
            ),
        )

    @staticmethod
    def fixture(
        check_type,
        *,
        outcome="PASS",
        suffix=None,
        event_time="2026-09-10T12:00:00-05:00",
        available_at="2026-09-10T12:30:00-05:00",
        source_tier="tier1",
    ):
        suffix = suffix or check_type.lower()
        return {
            "fixture_id": f"fixture:{suffix}",
            "check_type": check_type,
            "outcome": outcome,
            "reason": f"{check_type} replay result",
            "source_ref": f"timeline:{suffix}",
            "source_horizon": available_at,
            "source_tier": source_tier,
            "event_time": event_time,
            "available_to_engine_at": available_at,
            "expected": {"check": check_type},
            "observed": {"outcome": outcome},
        }

    def replay_fixtures(self, *, overrides=None):
        overrides = overrides or {}
        return [
            self.fixture(
                check_type,
                outcome=overrides.get(check_type, "PASS"),
            )
            for check_type in REQUIRED_REPLAY_CHECKS
        ]

    @staticmethod
    def promotion_checks(*, overrides=None):
        overrides = overrides or {}
        return [
            {
                "check_id": check_id,
                "outcome": overrides.get(check_id, "PASS"),
                "reason": f"{check_id} validation result",
            }
            for check_id in REQUIRED_PROMOTION_CHECKS
        ]

    @staticmethod
    def backcheck(**overrides):
        value = {
            "threshold_drift_magnitude": 0.25,
            "confidence_change": "MEDIUM -> MEDIUM-HIGH",
            "anchor_set_overlap": 0.75,
            "replay_error_change": "decreased",
            "current_frontier_effect": "no material frontier expansion",
            "reason": "new lower-state valid occurrence",
        }
        value.update(overrides)
        return value

    def evaluate(
        self,
        *,
        candidate=None,
        fixtures=None,
        checks=None,
        backcheck=None,
        replay_horizon="2026-09-15T16:00:00-05:00",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            candidate_evaluation_id=(
                candidate or self.candidate
            )["evaluation_id"],
            replay_horizon=replay_horizon,
            replay_fixtures=(
                self.replay_fixtures()
                if fixtures is None
                else fixtures
            ),
            promotion_checks=(
                self.promotion_checks()
                if checks is None
                else checks
            ),
            backcheck=(
                self.backcheck()
                if backcheck is None
                else backcheck
            ),
        )

    def test_full_pass_validates_candidate_for_later_promotion(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "CANDIDATE_REPLAY_VALIDATED_ELIGIBLE_FOR_PROMOTION",
        )
        self.assertEqual(result["status"], "VALIDATED")
        self.assertTrue(result["historical_replay_passed"])
        self.assertTrue(result["promotion_eligible"])
        self.assertTrue(result["live_promotion_eligible"])
        self.assertTrue(result["verification"]["ok"])

    def test_validation_does_not_promote_candidate(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["promotion_performed"])
        self.assertFalse(result["profile_promoted"])
        self.assertTrue(
            result["result"][
                "previous_validated_calibration_remains_controlling"
            ]
        )

    def test_each_required_replay_check_failure_fails_validation(self):
        for check_type in REQUIRED_REPLAY_CHECKS:
            with self.subTest(check_type=check_type):
                result = self.evaluate(
                    fixtures=self.replay_fixtures(
                        overrides={check_type: "FAIL"}
                    )
                )
                self.assertEqual(
                    result["result_state"],
                    "CANDIDATE_HISTORICAL_REPLAY_FAILED",
                )
                self.assertEqual(result["status"], "FAILED_VALIDATION")
                self.assertFalse(result["promotion_eligible"])

    def test_negative_control_failure_blocks_candidate(self):
        result = self.evaluate(
            fixtures=self.replay_fixtures(
                overrides={"DYADIC_NEGATIVE_CONTROL": "FAIL"}
            )
        )
        self.assertEqual(result["status"], "FAILED_VALIDATION")
        self.assertFalse(result["historical_replay_passed"])
        self.assertFalse(
            result["result"]["negative_control_validation_passed"]
        )

    def test_gate_censor_failure_blocks_candidate(self):
        result = self.evaluate(
            fixtures=self.replay_fixtures(
                overrides={"GATE_CENSOR_PRESERVATION": "FAIL"}
            )
        )
        self.assertEqual(result["status"], "FAILED_VALIDATION")

    def test_invalid_positive_exclusion_failure_blocks_candidate(self):
        result = self.evaluate(
            fixtures=self.replay_fixtures(
                overrides={"INVALID_POSITIVE_EXCLUSION": "FAIL"}
            )
        )
        self.assertEqual(result["status"], "FAILED_VALIDATION")

    def test_unknown_replay_check_routes_to_review(self):
        result = self.evaluate(
            fixtures=self.replay_fixtures(
                overrides={"COST_ORDERING": "UNKNOWN"}
            )
        )
        self.assertEqual(
            result["result_state"],
            "CANDIDATE_REPLAY_REVIEW_REQUIRED",
        )
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertFalse(result["historical_replay_passed"])
        self.assertFalse(result["promotion_eligible"])

    def test_missing_required_replay_check_routes_to_review(self):
        fixtures = [
            item
            for item in self.replay_fixtures()
            if item["check_type"] != "LOW_COST_REACHABILITY"
        ]
        result = self.evaluate(fixtures=fixtures)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["missing_required_check_count"], 1)

    def test_each_promotion_prerequisite_failure_fails_validation(self):
        for check_id in REQUIRED_PROMOTION_CHECKS:
            with self.subTest(check_id=check_id):
                result = self.evaluate(
                    checks=self.promotion_checks(
                        overrides={check_id: "FAIL"}
                    )
                )
                self.assertEqual(result["status"], "FAILED_VALIDATION")
                self.assertFalse(result["promotion_eligible"])

    def test_unknown_promotion_prerequisite_routes_to_review(self):
        result = self.evaluate(
            checks=self.promotion_checks(
                overrides={"LATEST_TIMELINE_USED": "UNKNOWN"}
            )
        )
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertFalse(result["promotion_eligible"])

    def test_missing_promotion_prerequisite_routes_to_review(self):
        checks = [
            item
            for item in self.promotion_checks()
            if item["check_id"] != "NO_CIRCULAR_ANCHOR"
        ]
        result = self.evaluate(checks=checks)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["missing_required_check_count"], 1)

    def test_missing_backcheck_routes_to_review_instead_of_fabricating_metrics(self):
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            candidate_evaluation_id=self.candidate["evaluation_id"],
            replay_horizon="2026-09-15T16:00:00-05:00",
            replay_fixtures=self.replay_fixtures(),
            promotion_checks=self.promotion_checks(),
            backcheck=None,
        )
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertFalse(result["result"]["backcheck_complete"])

    def test_partial_backcheck_routes_to_review(self):
        result = self.evaluate(
            backcheck=self.backcheck(anchor_set_overlap=None)
        )
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertFalse(result["result"]["backcheck_complete"])

    def test_late_available_fixture_is_versioned_and_cannot_hindsight_contaminate(self):
        fixtures = self.replay_fixtures()
        fixtures[0] = self.fixture(
            "LOW_COST_REACHABILITY",
            outcome="FAIL",
            suffix="late-low-cost",
            event_time="2026-09-10T12:00:00-05:00",
            available_at="2026-09-16T12:00:00-05:00",
        )
        result = self.evaluate(fixtures=fixtures)
        self.assertEqual(result["late_fixture_count"], 1)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertNotEqual(result["status"], "FAILED_VALIDATION")
        self.assertEqual(
            result["result"]["late_fixtures"][0]["reason"],
            "AVAILABLE_AFTER_REPLAY_HORIZON",
        )

    def test_future_event_is_excluded_from_prior_replay_horizon(self):
        fixtures = self.replay_fixtures()
        fixtures[0] = self.fixture(
            "LOW_COST_REACHABILITY",
            outcome="FAIL",
            suffix="future-low-cost",
            event_time="2026-09-16T12:00:00-05:00",
            available_at="2026-09-16T12:00:00-05:00",
        )
        result = self.evaluate(fixtures=fixtures)
        self.assertEqual(result["future_fixture_count"], 1)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(
            result["result"]["future_fixtures"][0]["reason"],
            "EVENT_AFTER_REPLAY_HORIZON",
        )

    def test_late_failure_does_not_override_in_horizon_pass(self):
        fixtures = self.replay_fixtures()
        fixtures.append(
            self.fixture(
                "LOW_COST_REACHABILITY",
                outcome="FAIL",
                suffix="late-duplicate-class",
                event_time="2026-09-10T12:00:00-05:00",
                available_at="2026-09-16T12:00:00-05:00",
            )
        )
        result = self.evaluate(fixtures=fixtures)
        self.assertEqual(result["status"], "VALIDATED")
        self.assertEqual(result["late_fixture_count"], 1)
        self.assertTrue(result["historical_replay_passed"])

    def test_historical_candidate_validates_without_live_promotion_eligibility(self):
        candidate = self.stage_candidate(
            candidate_key="candidate:historical-only",
            runtime_eligible=False,
        )
        result = self.evaluate(candidate=candidate)
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_CANDIDATE_VALIDATED_ELIGIBLE_FOR_VERSIONED_PROMOTION",
        )
        self.assertEqual(result["status"], "VALIDATED_HISTORICAL")
        self.assertTrue(result["promotion_eligible"])
        self.assertFalse(result["live_promotion_eligible"])

    def test_candidate_must_have_been_staged(self):
        candidate = self.staging.evaluate(
            relation_id=self.relation_id,
            source_lineage_id=self.lineage["lineage_id"],
            candidate_key="candidate:not-staged",
            trigger=self.trigger(),
            proposal=self.proposal(),
            anchor_history=[
                {
                    **self.anchor(),
                    "anchor_kind": "PENDING_UNREAD",
                }
            ],
        )
        self.assertFalse(candidate["candidate_staged"])
        with self.assertRaisesRegex(ValueError, "did not stage"):
            self.evaluate(candidate=candidate)

    def test_tampered_staged_candidate_fails_integrity_gate(self):
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE calibration_candidate_staging_evaluations
                SET result_state='TAMPERED'
                WHERE evaluation_id=?
                """,
                (self.candidate["evaluation_id"],),
            )
        with self.assertRaisesRegex(ValueError, "integrity verification"):
            self.evaluate()

    def test_candidate_from_other_relation_fails_closed(self):
        other = self.store.create_relation(
            person_a_id="person-c",
            person_b_id="person-d",
            label="Other",
        )
        with self.assertRaisesRegex(ValueError, "does not belong"):
            self.engine.evaluate(
                relation_id=other["relation_id"],
                candidate_evaluation_id=self.candidate["evaluation_id"],
                replay_horizon="2026-09-15T16:00:00-05:00",
                replay_fixtures=self.replay_fixtures(),
                promotion_checks=self.promotion_checks(),
                backcheck=self.backcheck(),
            )

    def test_replay_horizon_requires_timezone(self):
        with self.assertRaisesRegex(ValueError, "timezone offset"):
            self.evaluate(replay_horizon="2026-09-15T16:00:00")

    def test_fixture_event_time_requires_timezone(self):
        fixtures = self.replay_fixtures()
        fixtures[0]["event_time"] = "2026-09-10T12:00:00"
        with self.assertRaisesRegex(ValueError, "timezone offset"):
            self.evaluate(fixtures=fixtures)

    def test_fixture_available_time_requires_timezone(self):
        fixtures = self.replay_fixtures()
        fixtures[0]["available_to_engine_at"] = "2026-09-10T12:00:00"
        with self.assertRaisesRegex(ValueError, "timezone offset"):
            self.evaluate(fixtures=fixtures)

    def test_unsupported_fixture_check_fails_closed(self):
        bad = self.fixture("LOW_COST_REACHABILITY")
        bad["check_type"] = "MADE_UP_CHECK"
        with self.assertRaisesRegex(ValueError, "check_type"):
            self.evaluate(fixtures=[bad])

    def test_unsupported_fixture_outcome_fails_closed(self):
        bad = self.fixture("LOW_COST_REACHABILITY")
        bad["outcome"] = "MAYBE"
        with self.assertRaisesRegex(ValueError, "outcome"):
            self.evaluate(fixtures=[bad])

    def test_unsupported_fixture_source_tier_fails_closed(self):
        bad = self.fixture(
            "LOW_COST_REACHABILITY",
            source_tier="tier9",
        )
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(fixtures=[bad])

    def test_conflicting_duplicate_fixture_id_fails_closed(self):
        fixture = self.fixture("LOW_COST_REACHABILITY")
        changed = dict(fixture)
        changed["outcome"] = "FAIL"
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            self.evaluate(fixtures=[fixture, changed])

    def test_equivalent_duplicate_fixture_is_deduped(self):
        fixtures = self.replay_fixtures()
        fixtures.append(dict(fixtures[0]))
        result = self.evaluate(fixtures=fixtures)
        self.assertEqual(result["included_fixture_count"], 6)
        self.assertEqual(len(result["replay_fixtures"]), 6)

    def test_conflicting_duplicate_promotion_check_fails_closed(self):
        checks = self.promotion_checks()
        checks.append(
            {
                "check_id": checks[0]["check_id"],
                "outcome": "FAIL",
                "reason": "conflicting duplicate",
            }
        )
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            self.evaluate(checks=checks)

    def test_backcheck_numeric_guards_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            self.evaluate(
                backcheck=self.backcheck(
                    threshold_drift_magnitude=-1
                )
            )
        with self.assertRaisesRegex(ValueError, "within 0..1"):
            self.evaluate(
                backcheck=self.backcheck(anchor_set_overlap=1.5)
            )

    def test_fixture_payload_must_be_json_serializable(self):
        bad = self.fixture("LOW_COST_REACHABILITY")
        bad["observed"] = object()
        with self.assertRaisesRegex(ValueError, "JSON serializable"):
            self.evaluate(fixtures=[bad])

    def test_all_source_tiers_are_preserved_and_output_is_tier3(self):
        fixtures = self.replay_fixtures()
        fixtures[0]["source_tier"] = "tier2"
        result = self.evaluate(fixtures=fixtures)
        low_cost = next(
            item
            for item in result["replay_fixtures"]
            if item["check_type"] == "LOW_COST_REACHABILITY"
        )
        self.assertEqual(low_cost["source_tier"], "tier2")
        self.assertEqual(result["metadata"]["output_source_tier"], "tier3")
        self.assertFalse(
            result["metadata"]["derived_output_can_upgrade_source_tier"]
        )

    def test_failure_explicitly_falls_back_to_previous_validated_calibration(self):
        result = self.evaluate(
            fixtures=self.replay_fixtures(
                overrides={"COST_ORDERING": "FAIL"}
            )
        )
        self.assertTrue(
            result["result"]["fallback_to_previous_validated_on_failure"]
        )
        self.assertTrue(
            result["result"][
                "previous_validated_calibration_remains_controlling"
            ]
        )

    def test_review_does_not_claim_failure_fallback(self):
        result = self.evaluate(
            fixtures=self.replay_fixtures(
                overrides={"COST_ORDERING": "UNKNOWN"}
            )
        )
        self.assertFalse(
            result["result"]["fallback_to_previous_validated_on_failure"]
        )
        self.assertTrue(
            result["result"][
                "previous_validated_calibration_remains_controlling"
            ]
        )

    def test_validation_does_not_create_source_observation(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["source_observation_created"])
        self.assertFalse(
            result["metadata"]["simulation_output_becomes_source_evidence"]
        )

    def test_calibration_confidence_is_not_relationship_probability(self):
        self.assertFalse(
            self.evaluate()["metadata"][
                "calibration_confidence_becomes_relationship_probability"
            ]
        )

    def test_no_hindsight_firewall_is_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertTrue(
            metadata["late_source_and_partial_horizons_remain_versioned"]
        )
        self.assertFalse(metadata["hindsight_contamination_allowed"])

    def test_no_authoritative_mutation_occurs(self):
        result = self.evaluate()
        metadata = result["metadata"]
        for key in (
            "evaluation_mutates_source_evidence",
            "evaluation_mutates_wall_state",
            "evaluation_mutates_center",
            "evaluation_mutates_thresholds",
            "evaluation_mutates_calibration_overlay",
            "evaluation_promotes_calibration_profile",
        ):
            self.assertFalse(metadata[key])
        self.assertFalse(result["wall_mutated"])
        self.assertFalse(result["center_mutated"])
        self.assertFalse(result["thresholds_mutated"])
        self.assertFalse(result["profile_promoted"])

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_137_freeze_policy_implemented_here",
            "cap_138_center_hold_implemented_here",
            "cap_139_confidence_strengthening_implemented_here",
            "cap_196_residual_tracking_implemented_here",
            "cap_197_candidate_staging_implemented_here",
            "cap_199_append_only_promotion_implemented_here",
        ):
            self.assertFalse(metadata[key])

    def test_source_contract_freezes_required_checks_and_promotion_separation(self):
        contract = self.evaluate()["source_manifest"]["source_contract"]
        self.assertEqual(
            contract["required_replay_checks"],
            list(REQUIRED_REPLAY_CHECKS),
        )
        self.assertEqual(
            contract["required_promotion_checks"],
            list(REQUIRED_PROMOTION_CHECKS),
        )
        self.assertFalse(
            contract["late_source_can_rewrite_prior_replay_result"]
        )
        self.assertFalse(
            contract["validated_candidate_is_promoted_here"]
        )

    def test_backcheck_metrics_are_preserved(self):
        backcheck = self.backcheck(
            threshold_drift_magnitude=0.125,
            anchor_set_overlap=0.625,
        )
        result = self.evaluate(backcheck=backcheck)
        self.assertEqual(
            result["backcheck"]["threshold_drift_magnitude"],
            0.125,
        )
        self.assertEqual(
            result["backcheck"]["anchor_set_overlap"],
            0.625,
        )

    def test_equivalent_request_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["validation_id"], second["validation_id"])

    def test_changed_fixture_or_check_creates_new_validation_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            fixtures=self.replay_fixtures(
                overrides={"LOW_COST_REACHABILITY": "FAIL"}
            )
        )
        third = self.evaluate(
            checks=self.promotion_checks(
                overrides={
                    "NO_MATERIAL_FRONTIER_CONFLICT": "UNKNOWN"
                }
            )
        )
        self.assertNotEqual(first["validation_id"], second["validation_id"])
        self.assertNotEqual(first["validation_id"], third["validation_id"])
        self.assertTrue(
            self.engine.verify_validation(first["validation_id"])["ok"]
        )

    def test_validation_row_tamper_is_detected_and_blocks_dedupe(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE calibration_historical_replay_validations
                SET result_state='TAMPERED'
                WHERE validation_id=?
                """,
                (first["validation_id"],),
            )
        verification = self.engine.verify_validation(first["validation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("result_state_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.evaluate()

    def test_manifest_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM calibration_historical_replay_validations
                WHERE validation_id=?
                """,
                (first["validation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["backcheck"]["reason"] = "tampered"
            con.execute(
                """
                UPDATE calibration_historical_replay_validations
                SET source_manifest_json=?
                WHERE validation_id=?
                """,
                (json.dumps(manifest), first["validation_id"]),
            )
        verification = self.engine.verify_validation(first["validation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("backcheck_mismatch", verification["errors"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_list_filter_and_required_identity_validation(self):
        wanted = self.evaluate()
        other_candidate = self.stage_candidate(
            candidate_key="candidate:other"
        )
        self.evaluate(candidate=other_candidate)
        items = self.engine.list_validations(
            self.relation_id,
            candidate_key=self.candidate["candidate_key"],
        )
        self.assertEqual(
            [item["candidate_key"] for item in items],
            [self.candidate["candidate_key"]],
        )
        self.assertIn(
            wanted["validation_id"],
            [item["validation_id"] for item in items],
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                candidate_evaluation_id=self.candidate["evaluation_id"],
                replay_horizon="2026-09-15T16:00:00-05:00",
                replay_fixtures=self.replay_fixtures(),
                promotion_checks=self.promotion_checks(),
                backcheck=self.backcheck(),
            )

    def test_authority_partition_is_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(
            metadata["primary_authority_law"],
            PRIMARY_AUTHORITY_LAW,
        )
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(metadata["owner"], "Calibration/Validator")


if __name__ == "__main__":
    unittest.main()
