import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_calibration_append_only_promotion import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    CalibrationAppendOnlyPromotionEngine,
)
from services.relational.msc_calibration_candidate_staging import (
    REQUIRED_WRITE_RULES,
    CalibrationCandidateStagingEngine,
)
from services.relational.msc_calibration_historical_replay_validation import (
    REQUIRED_PROMOTION_CHECKS,
    REQUIRED_REPLAY_CHECKS,
    CalibrationHistoricalReplayValidationEngine,
)
from services.relational.msc_relational_calibration_registry import (
    RelationalCalibrationRegistry,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class CalibrationAppendOnlyPromotionEngineTests(unittest.TestCase):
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
        self.validator = CalibrationHistoricalReplayValidationEngine(
            self.store,
            self.staging,
        )
        self.engine = CalibrationAppendOnlyPromotionEngine(
            self.store,
            self.validator,
        )
        self.candidate = self.stage_candidate()
        self.validation = self.validate_candidate(self.candidate)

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
    def trigger(*, runtime_eligible=True, suffix="1"):
        return {
            "trigger_kind": "RESIDUAL",
            "trigger_ref": f"residual:sample-{suffix}",
            "source_ref": f"timeline:packet-{suffix}",
            "source_horizon": "2026-09-15T15:43:00-05:00",
            "source_tier": "tier1",
            "runtime_eligible": runtime_eligible,
        }

    @staticmethod
    def proposal(*, target="R2-maintenance", delta=-0.25):
        return {
            "target_key": target,
            "previous_state": {"center": 4.0, "confidence": "MEDIUM"},
            "candidate_state": {
                "center": 4.0 + delta,
                "confidence": "MEDIUM-HIGH",
            },
            "delta": {"center": delta},
            "reason": "validated naturalistic residual/anchor update",
            "material_motion_requested": True,
        }

    @staticmethod
    def anchor(*, runtime_eligible=True, suffix="1", kind="OCCURRENCE"):
        return {
            "anchor_id": f"anchor-{suffix}",
            "metric_key": "R2-maintenance",
            "anchor_kind": kind,
            "source_ref": f"timeline:anchor-{suffix}",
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
        suffix="1",
        anchor_kind="OCCURRENCE",
    ):
        return self.staging.evaluate(
            relation_id=self.relation_id,
            source_lineage_id=self.lineage["lineage_id"],
            candidate_key=candidate_key,
            trigger=self.trigger(
                runtime_eligible=runtime_eligible,
                suffix=suffix,
            ),
            proposal=self.proposal(),
            anchor_history=[
                self.anchor(
                    runtime_eligible=runtime_eligible,
                    suffix=suffix,
                    kind=anchor_kind,
                )
            ],
        )

    @staticmethod
    def fixture(
        check_type,
        *,
        outcome="PASS",
        suffix=None,
    ):
        suffix = suffix or check_type.lower()
        return {
            "fixture_id": f"fixture:{suffix}",
            "check_type": check_type,
            "outcome": outcome,
            "reason": f"{check_type} replay result",
            "source_ref": f"timeline:{suffix}",
            "source_horizon": "2026-09-10T12:30:00-05:00",
            "source_tier": "tier1",
            "event_time": "2026-09-10T12:00:00-05:00",
            "available_to_engine_at": "2026-09-10T12:30:00-05:00",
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
    def backcheck():
        return {
            "threshold_drift_magnitude": 0.25,
            "confidence_change": "MEDIUM -> MEDIUM-HIGH",
            "anchor_set_overlap": 0.75,
            "replay_error_change": "decreased",
            "current_frontier_effect": "no material frontier expansion",
            "reason": "new lower-state valid occurrence",
        }

    def validate_candidate(
        self,
        candidate,
        *,
        fixture_overrides=None,
        check_overrides=None,
    ):
        return self.validator.evaluate(
            relation_id=self.relation_id,
            candidate_evaluation_id=candidate["evaluation_id"],
            replay_horizon="2026-09-15T16:00:00-05:00",
            replay_fixtures=self.replay_fixtures(
                overrides=fixture_overrides
            ),
            promotion_checks=self.promotion_checks(
                overrides=check_overrides
            ),
            backcheck=self.backcheck(),
        )

    def promote(
        self,
        *,
        validation=None,
        expected="LT-RS-CAL-0.8",
        new_version="LT-RS-CAL-0.9",
    ):
        return self.engine.promote(
            relation_id=self.relation_id,
            validation_id=(validation or self.validation)[
                "validation_id"
            ],
            expected_current_head_version=expected,
            new_version=new_version,
        )

    def test_bootstrap_head_uses_promoted_source_lineage(self):
        head = self.engine.current_head(self.relation_id)
        self.assertEqual(head["head_kind"], "SOURCE_LINEAGE_BOOTSTRAP")
        self.assertEqual(head["live_version"], "LT-RS-CAL-0.8")
        self.assertEqual(
            head["source_lineage_id"],
            self.lineage["lineage_id"],
        )

    def test_validated_live_candidate_promotes_new_version(self):
        result = self.promote()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["promotion_lane"], "LIVE")
        self.assertEqual(
            result["promotion_status"],
            "VALIDATED_AND_PROMOTED",
        )
        self.assertTrue(result["live_head_advanced"])
        self.assertEqual(result["new_version"], "LT-RS-CAL-0.9")
        self.assertEqual(
            result["predecessor_version"],
            "LT-RS-CAL-0.8",
        )
        self.assertTrue(result["verification"]["ok"])

    def test_live_promotion_advances_head_pointer(self):
        result = self.promote()
        head = self.engine.current_head(self.relation_id)
        self.assertEqual(head["head_kind"], "CAP199_PROMOTED_VERSION")
        self.assertEqual(head["live_version"], "LT-RS-CAL-0.9")
        self.assertEqual(
            head["live_promotion_id"],
            result["promotion_id"],
        )

    def test_prior_source_lineage_is_not_rewritten(self):
        before = self.registry.source_calibrations(
            self.relation_id,
            limit=20,
        )
        self.promote()
        after = self.registry.source_calibrations(
            self.relation_id,
            limit=20,
        )
        self.assertEqual(before, after)

    def test_promotion_artifact_preserves_candidate_state_and_delta(self):
        result = self.promote()
        self.assertEqual(
            result["artifact"]["candidate_state"],
            self.candidate["proposal"]["candidate_state"],
        )
        self.assertEqual(
            result["artifact"]["candidate_delta"],
            self.candidate["proposal"]["delta"],
        )
        self.assertEqual(
            result["artifact"]["candidate_reason"],
            self.candidate["proposal"]["reason"],
        )

    def test_backcheck_is_preserved_in_promoted_artifact(self):
        result = self.promote()
        self.assertEqual(
            result["artifact"]["backcheck"],
            self.validation["backcheck"],
        )

    def test_promotion_output_is_tier3_not_source_observation(self):
        result = self.promote()
        self.assertEqual(result["artifact"]["source_tier"], "tier3")
        self.assertFalse(
            result["artifact"]["source_observation_created"]
        )
        self.assertFalse(
            result["metadata"]["derived_output_can_upgrade_source_tier"]
        )

    def test_previous_version_overwritten_is_explicitly_false(self):
        result = self.promote()
        self.assertFalse(
            result["artifact"]["previous_version_overwritten"]
        )
        self.assertTrue(
            result["metadata"]["never_overwrite_previous_version"]
        )

    def test_sequential_live_promotions_form_append_only_chain(self):
        first = self.promote()
        candidate2 = self.stage_candidate(
            candidate_key="candidate:R2:v2",
            suffix="2",
        )
        validation2 = self.validate_candidate(candidate2)
        second = self.promote(
            validation=validation2,
            expected="LT-RS-CAL-0.9",
            new_version="LT-RS-CAL-1.0",
        )
        history = self.engine.list_promotions(self.relation_id)
        by_id = {item["promotion_id"]: item for item in history}
        self.assertIn(first["promotion_id"], by_id)
        self.assertIn(second["promotion_id"], by_id)
        self.assertEqual(
            second["predecessor_version"],
            "LT-RS-CAL-0.9",
        )
        self.assertEqual(
            by_id[first["promotion_id"]]["new_version"],
            "LT-RS-CAL-0.9",
        )

    def test_stale_current_head_expectation_fails_closed(self):
        self.promote()
        candidate2 = self.stage_candidate(
            candidate_key="candidate:R2:stale",
            suffix="2",
        )
        validation2 = self.validate_candidate(candidate2)
        with self.assertRaisesRegex(ValueError, "stale current-head"):
            self.promote(
                validation=validation2,
                expected="LT-RS-CAL-0.8",
                new_version="LT-RS-CAL-1.0",
            )

    def test_new_version_must_increment_current_live_head(self):
        with self.assertRaisesRegex(ValueError, "must increment"):
            self.promote(new_version="LT-RS-CAL-0.7")

    def test_same_version_as_predecessor_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "must differ"):
            self.promote(new_version="LT-RS-CAL-0.8")

    def test_invalid_version_format_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "numeric-version"):
            self.promote(new_version="calibration-next")

    def test_numeric_version_comparison_treats_point_ten_after_point_nine(self):
        first = self.promote()
        self.assertEqual(first["new_version"], "LT-RS-CAL-0.9")
        candidate2 = self.stage_candidate(
            candidate_key="candidate:R2:point-ten",
            suffix="2",
        )
        validation2 = self.validate_candidate(candidate2)
        second = self.promote(
            validation=validation2,
            expected="LT-RS-CAL-0.9",
            new_version="LT-RS-CAL-0.10",
        )
        self.assertEqual(second["new_version"], "LT-RS-CAL-0.10")

    def test_patch_style_version_increment_is_supported(self):
        result = self.promote(new_version="LT-RS-CAL-0.8.1")
        self.assertEqual(result["new_version"], "LT-RS-CAL-0.8.1")

    def test_duplicate_version_collision_fails_closed(self):
        self.promote()
        candidate2 = self.stage_candidate(
            candidate_key="candidate:R2:collision",
            suffix="2",
        )
        validation2 = self.validate_candidate(candidate2)
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.promote(
                validation=validation2,
                expected="LT-RS-CAL-0.8",
                new_version="LT-RS-CAL-0.9",
            )

    def test_failed_replay_validation_cannot_promote(self):
        failed = self.validate_candidate(
            self.candidate,
            fixture_overrides={"COST_ORDERING": "FAIL"},
        )
        self.assertEqual(failed["status"], "FAILED_VALIDATION")
        with self.assertRaisesRegex(ValueError, "not promotable"):
            self.promote(validation=failed)

    def test_review_required_validation_cannot_promote(self):
        review = self.validate_candidate(
            self.candidate,
            fixture_overrides={"COST_ORDERING": "UNKNOWN"},
        )
        self.assertEqual(review["status"], "REVIEW_REQUIRED")
        with self.assertRaisesRegex(ValueError, "not promotable"):
            self.promote(validation=review)

    def test_tampered_validation_fails_integrity_gate(self):
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE calibration_historical_replay_validations
                SET result_state='TAMPERED'
                WHERE validation_id=?
                """,
                (self.validation["validation_id"],),
            )
        with self.assertRaisesRegex(ValueError, "integrity verification"):
            self.promote()

    def test_candidate_review_state_blocks_promotion_even_if_validation_receipt_is_pass(self):
        candidate = self.stage_candidate(
            candidate_key="candidate:contradiction",
            suffix="3",
            anchor_kind="CONTRADICTORY",
        )
        self.assertEqual(candidate["status"], "REVIEW_REQUIRED")
        validation = self.validate_candidate(candidate)
        self.assertEqual(validation["status"], "VALIDATED")
        with self.assertRaisesRegex(ValueError, "unresolved review state"):
            self.promote(validation=validation)

    def test_historical_candidate_promotes_version_without_advancing_live_head(self):
        historical = self.stage_candidate(
            candidate_key="candidate:historical",
            runtime_eligible=False,
            suffix="h",
        )
        validation = self.validate_candidate(historical)
        self.assertEqual(validation["status"], "VALIDATED_HISTORICAL")
        result = self.promote(
            validation=validation,
            new_version="LT-RS-CAL-0.8.1",
        )
        self.assertEqual(result["promotion_lane"], "HISTORICAL")
        self.assertFalse(result["live_head_advanced"])
        head = self.engine.current_head(self.relation_id)
        self.assertEqual(head["live_version"], "LT-RS-CAL-0.8")
        self.assertEqual(head["head_kind"], "SOURCE_LINEAGE_BOOTSTRAP")

    def test_historical_version_must_increment_source_lineage_version(self):
        historical = self.stage_candidate(
            candidate_key="candidate:historical-low-version",
            runtime_eligible=False,
            suffix="h2",
        )
        validation = self.validate_candidate(historical)
        with self.assertRaisesRegex(ValueError, "must increment"):
            self.promote(
                validation=validation,
                new_version="LT-RS-CAL-0.7",
            )

    def test_historical_promotion_does_not_block_later_distinct_live_promotion(self):
        historical = self.stage_candidate(
            candidate_key="candidate:historical-first",
            runtime_eligible=False,
            suffix="h3",
        )
        historical_validation = self.validate_candidate(historical)
        self.promote(
            validation=historical_validation,
            new_version="LT-RS-CAL-0.8.1",
        )
        live = self.promote(new_version="LT-RS-CAL-0.9")
        self.assertTrue(live["live_head_advanced"])
        self.assertEqual(
            self.engine.current_head(self.relation_id)["live_version"],
            "LT-RS-CAL-0.9",
        )

    def test_historical_promotion_version_is_globally_unique(self):
        historical = self.stage_candidate(
            candidate_key="candidate:historical-unique",
            runtime_eligible=False,
            suffix="h4",
        )
        validation = self.validate_candidate(historical)
        self.promote(
            validation=validation,
            new_version="LT-RS-CAL-0.8.1",
        )
        historical2 = self.stage_candidate(
            candidate_key="candidate:historical-unique-2",
            runtime_eligible=False,
            suffix="h5",
        )
        validation2 = self.validate_candidate(historical2)
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.promote(
                validation=validation2,
                new_version="LT-RS-CAL-0.8.1",
            )

    def test_missing_promoted_source_head_returns_explicit_unknown(self):
        other = self.store.create_relation(
            person_a_id="person-x",
            person_b_id="person-y",
            label="No calibration",
        )
        head = self.engine.current_head(other["relation_id"])
        self.assertEqual(
            head["head_kind"],
            "UNKNOWN_NO_PROMOTED_CALIBRATION",
        )
        self.assertIsNone(head["live_version"])

    def test_live_promotion_requires_current_head(self):
        other = self.store.create_relation(
            person_a_id="person-c",
            person_b_id="person-d",
            label="Other",
        )
        lineage = self.make_lineage(
            relation_id=other["relation_id"],
            version="LT-RS-CAL-0.8",
            revision="z",
        )
        staging = CalibrationCandidateStagingEngine(self.store)
        validator = CalibrationHistoricalReplayValidationEngine(
            self.store,
            staging,
        )
        engine = CalibrationAppendOnlyPromotionEngine(
            self.store,
            validator,
        )
        candidate = staging.evaluate(
            relation_id=other["relation_id"],
            source_lineage_id=lineage["lineage_id"],
            candidate_key="candidate:other",
            trigger=self.trigger(suffix="other"),
            proposal=self.proposal(),
            anchor_history=[self.anchor(suffix="other")],
        )
        validation = validator.evaluate(
            relation_id=other["relation_id"],
            candidate_evaluation_id=candidate["evaluation_id"],
            replay_horizon="2026-09-15T16:00:00-05:00",
            replay_fixtures=self.replay_fixtures(),
            promotion_checks=self.promotion_checks(),
            backcheck=self.backcheck(),
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calibration_source_lineage
                SET legacy_promoted=0
                WHERE lineage_id=?
                """,
                (lineage["lineage_id"],),
            )
        with self.assertRaisesRegex(ValueError, "no current promoted"):
            engine.promote(
                relation_id=other["relation_id"],
                validation_id=validation["validation_id"],
                expected_current_head_version="LT-RS-CAL-0.8",
                new_version="LT-RS-CAL-0.9",
            )

    def test_validation_from_other_relation_fails_closed(self):
        other = self.store.create_relation(
            person_a_id="person-e",
            person_b_id="person-f",
            label="Wrong relation",
        )
        with self.assertRaisesRegex(ValueError, "does not belong"):
            self.engine.promote(
                relation_id=other["relation_id"],
                validation_id=self.validation["validation_id"],
                expected_current_head_version="LT-RS-CAL-0.8",
                new_version="LT-RS-CAL-0.9",
            )

    def test_promotion_does_not_mutate_wall_gates_consent_or_relationship_state(self):
        result = self.promote()
        for key in (
            "promotion_mutates_source_evidence",
            "promotion_mutates_wall_state",
            "promotion_mutates_gate_state",
            "promotion_mutates_consent",
            "promotion_mutates_relationship_state",
        ):
            self.assertFalse(result["metadata"][key])
        self.assertFalse(result["wall_mutated"])
        self.assertFalse(result["gate_state_mutated"])
        self.assertFalse(result["consent_mutated"])
        self.assertFalse(result["relationship_state_mutated"])

    def test_promotion_does_not_create_relationship_probability(self):
        result = self.promote()
        self.assertFalse(
            result["metadata"]["promotion_creates_relationship_probability"]
        )

    def test_current_head_pointer_is_separate_from_immutable_history(self):
        first = self.promote()
        candidate2 = self.stage_candidate(
            candidate_key="candidate:pointer-separation",
            suffix="2",
        )
        validation2 = self.validate_candidate(candidate2)
        second = self.promote(
            validation=validation2,
            expected="LT-RS-CAL-0.9",
            new_version="LT-RS-CAL-1.0",
        )
        history = self.engine.list_promotions(self.relation_id)
        self.assertEqual(len(history), 2)
        self.assertEqual(
            self.engine.current_head(self.relation_id)["live_promotion_id"],
            second["promotion_id"],
        )
        self.assertIn(
            first["promotion_id"],
            [item["promotion_id"] for item in history],
        )

    def test_equivalent_promotion_request_deduplicates_after_verification(self):
        first = self.promote()
        second = self.promote()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["promotion_id"], second["promotion_id"])

    def test_deduped_promotion_survives_head_advancement(self):
        first = self.promote()
        candidate2 = self.stage_candidate(
            candidate_key="candidate:advance-after-first",
            suffix="2",
        )
        validation2 = self.validate_candidate(candidate2)
        self.promote(
            validation=validation2,
            expected="LT-RS-CAL-0.9",
            new_version="LT-RS-CAL-1.0",
        )
        repeated_first = self.promote()
        self.assertTrue(repeated_first["deduplicated"])
        self.assertEqual(
            repeated_first["promotion_id"],
            first["promotion_id"],
        )
        self.assertEqual(
            repeated_first["current_head"]["live_version"],
            "LT-RS-CAL-1.0",
        )

    def test_promotion_row_tamper_is_detected_and_blocks_dedupe(self):
        first = self.promote()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE calibration_promoted_versions
                SET promotion_status='TAMPERED'
                WHERE promotion_id=?
                """,
                (first["promotion_id"],),
            )
        verification = self.engine.verify_promotion(
            first["promotion_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("promotion_status_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.promote()

    def test_manifest_tamper_is_detected(self):
        first = self.promote()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM calibration_promoted_versions
                WHERE promotion_id=?
                """,
                (first["promotion_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["new_version"] = "LT-RS-CAL-99.0"
            con.execute(
                """
                UPDATE calibration_promoted_versions
                SET source_manifest_json=?
                WHERE promotion_id=?
                """,
                (json.dumps(manifest), first["promotion_id"]),
            )
        verification = self.engine.verify_promotion(
            first["promotion_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("new_version_mismatch", verification["errors"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_artifact_tamper_is_detected(self):
        first = self.promote()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT artifact_json
                FROM calibration_promoted_versions
                WHERE promotion_id=?
                """,
                (first["promotion_id"],),
            ).fetchone()
            artifact = json.loads(row["artifact_json"])
            artifact["previous_version_overwritten"] = True
            con.execute(
                """
                UPDATE calibration_promoted_versions
                SET artifact_json=?
                WHERE promotion_id=?
                """,
                (json.dumps(artifact), first["promotion_id"]),
            )
        verification = self.engine.verify_promotion(
            first["promotion_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("artifact_payload_mismatch", verification["errors"])

    def test_required_identity_fields_fail_closed(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.promote(
                relation_id="",
                validation_id=self.validation["validation_id"],
                expected_current_head_version="LT-RS-CAL-0.8",
                new_version="LT-RS-CAL-0.9",
            )

    def test_list_promotions_requires_relation(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.list_promotions("")

    def test_current_head_requires_relation(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.current_head("")

    def test_list_promotions_returns_append_only_receipts(self):
        first = self.promote()
        items = self.engine.list_promotions(self.relation_id)
        self.assertIn(
            first["promotion_id"],
            [item["promotion_id"] for item in items],
        )

    def test_semantic_schema_and_source_horizon_are_preserved(self):
        result = self.promote()
        self.assertEqual(
            result["semantic_schema"],
            self.candidate["semantic_schema"],
        )
        self.assertEqual(
            result["source_horizon"],
            self.candidate["source_horizon"],
        )

    def test_promotion_receipt_references_validation_and_candidate(self):
        result = self.promote()
        self.assertEqual(
            result["validation_id"],
            self.validation["validation_id"],
        )
        self.assertEqual(
            result["candidate_evaluation_id"],
            self.candidate["evaluation_id"],
        )
        self.assertEqual(
            result["candidate_key"],
            self.candidate["candidate_key"],
        )

    def test_source_contract_freezes_append_only_and_replay_gate(self):
        contract = self.promote()["source_manifest"][
            "source_contract"
        ]
        self.assertTrue(contract["never_overwrite_previous_version"])
        self.assertTrue(contract["promote_only_after_validation"])
        self.assertTrue(contract["historical_replay_required"])
        self.assertTrue(
            contract["previous_version_preserved_for_backcheck"]
        )
        self.assertFalse(
            contract[
                "growth_engine_may_promote_without_replay_validation"
            ]
        )

    def test_adjacent_calibration_capabilities_remain_separate(self):
        metadata = self.promote()["metadata"]
        for key in (
            "cap_137_freeze_policy_implemented_here",
            "cap_138_center_hold_implemented_here",
            "cap_139_confidence_strengthening_implemented_here",
            "cap_196_residual_tracking_implemented_here",
            "cap_197_candidate_staging_implemented_here",
            "cap_198_historical_replay_validation_implemented_here",
        ):
            self.assertFalse(metadata[key])

    def test_authority_partition_is_explicit(self):
        metadata = self.promote()["metadata"]
        self.assertEqual(
            metadata["primary_authority_law"],
            PRIMARY_AUTHORITY_LAW,
        )
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(
            metadata["owner"],
            "Calibration/Promotion Manager",
        )


if __name__ == "__main__":
    unittest.main()
