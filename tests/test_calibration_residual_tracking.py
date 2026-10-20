import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_calibration_residual_tracking import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    REQUIRED_WRITE_RULES,
    SCHEMA,
    CalibrationResidualTrackingEngine,
)
from services.relational.msc_relational_calibration_registry import (
    RelationalCalibrationRegistry,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class CalibrationResidualTrackingEngineTests(unittest.TestCase):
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
        self.engine = CalibrationResidualTrackingEngine(self.store)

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
    def sample(
        *,
        sample_id="sample-1",
        metric_key="R2-maintenance",
        predicted=4.0,
        observed=4.5,
        tolerance=None,
        status="OBSERVED",
        source_tier="tier1",
        runtime_eligible=True,
        source_ref="timeline:packet-1",
        source_horizon="2026-09-15T15:43:00-05:00",
    ):
        return {
            "sample_id": sample_id,
            "metric_key": metric_key,
            "predicted": predicted,
            "observed": observed,
            "declared_tolerance": tolerance,
            "observation_status": status,
            "source_ref": source_ref,
            "source_horizon": source_horizon,
            "source_tier": source_tier,
            "runtime_eligible": runtime_eligible,
        }

    def evaluate(self, *, samples=None, lineage_id=None):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            source_lineage_id=lineage_id or self.lineage["lineage_id"],
            sample_history=(
                [self.sample()] if samples is None else samples
            ),
        )

    def test_tracks_observed_minus_predicted_residual(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["result_state"], "RESIDUALS_TRACKED_NONZERO")
        self.assertEqual(result["status"], "TRACKED")
        sample = result["result"]["sample_results"][0]
        self.assertEqual(sample["residual"], 0.5)
        self.assertEqual(sample["residual_direction"], "ABOVE_PREDICTION")
        self.assertTrue(result["verification"]["ok"])

    def test_zero_residual_is_preserved_as_exact_fit(self):
        result = self.evaluate(
            samples=[self.sample(observed=4.0)]
        )
        self.assertEqual(result["result_state"], "RESIDUALS_TRACKED_ZERO_ONLY")
        sample = result["result"]["sample_results"][0]
        self.assertEqual(sample["residual"], 0.0)
        self.assertEqual(sample["residual_direction"], "MATCHED_PREDICTION")

    def test_negative_residual_preserves_direction(self):
        result = self.evaluate(
            samples=[self.sample(observed=3.25)]
        )
        sample = result["result"]["sample_results"][0]
        self.assertEqual(sample["residual"], -0.75)
        self.assertEqual(sample["residual_direction"], "BELOW_PREDICTION")

    def test_declared_tolerance_is_used_without_defaulting(self):
        within = self.evaluate(
            samples=[self.sample(tolerance=0.5)]
        )
        outside = self.evaluate(
            samples=[
                self.sample(
                    sample_id="sample-2",
                    tolerance=0.1,
                    source_ref="timeline:packet-2",
                )
            ]
        )
        no_tolerance = self.evaluate(
            samples=[
                self.sample(
                    sample_id="sample-3",
                    tolerance=None,
                    source_ref="timeline:packet-3",
                )
            ]
        )
        self.assertEqual(
            within["result"]["sample_results"][0]["tolerance_class"],
            "WITHIN_DECLARED_TOLERANCE",
        )
        self.assertEqual(
            outside["result"]["sample_results"][0]["tolerance_class"],
            "OUTSIDE_DECLARED_TOLERANCE",
        )
        self.assertEqual(
            no_tolerance["result"]["sample_results"][0]["tolerance_class"],
            "UNCLASSIFIED_NO_DECLARED_TOLERANCE",
        )
        self.assertIsNone(no_tolerance["result"]["default_tolerance"])
        self.assertFalse(
            no_tolerance["metadata"]["default_tolerance_invented"]
        )

    def test_dimensions_are_not_naively_averaged(self):
        result = self.evaluate(
            samples=[
                self.sample(
                    sample_id="r",
                    metric_key="R",
                    predicted=10,
                    observed=12,
                    source_ref="timeline:r",
                ),
                self.sample(
                    sample_id="s",
                    metric_key="S",
                    predicted=10,
                    observed=8,
                    source_ref="timeline:s",
                ),
            ]
        )
        self.assertEqual(result["comparable_sample_count"], 2)
        self.assertIsNone(result["result"]["cross_dimension_aggregate"])
        self.assertFalse(
            result["metadata"]["cross_dimension_average_invented"]
        )
        self.assertEqual(
            [item["residual"] for item in result["result"]["sample_results"]],
            [2.0, -2.0],
        )

    def test_empty_history_is_explicit_unknown(self):
        result = self.evaluate(samples=[])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_RESIDUAL_SAMPLES",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_missing_pair_is_unknown_not_zero(self):
        result = self.evaluate(
            samples=[
                self.sample(
                    observed=None,
                    status="MISSING",
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_COMPARABLE_PAIRS",
        )
        sample = result["result"]["sample_results"][0]
        self.assertFalse(sample["comparable"])
        self.assertIsNone(sample["residual"])
        self.assertEqual(result["unknown_sample_count"], 1)
        self.assertFalse(result["metadata"]["missing_values_become_zero"])

    def test_partial_history_preserves_missing_sample(self):
        result = self.evaluate(
            samples=[
                self.sample(),
                self.sample(
                    sample_id="missing",
                    observed=None,
                    status="MISSING",
                    source_ref="timeline:missing",
                ),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "RESIDUALS_TRACKED_WITH_UNKNOWN_SAMPLES",
        )
        self.assertEqual(result["status"], "TRACKED_PARTIAL")
        self.assertEqual(result["comparable_sample_count"], 1)
        self.assertEqual(result["unknown_sample_count"], 1)

    def test_censored_sample_is_not_fabricated_as_observation(self):
        result = self.evaluate(
            samples=[
                self.sample(
                    predicted=None,
                    observed=None,
                    status="CENSORED",
                )
            ]
        )
        sample = result["result"]["sample_results"][0]
        self.assertFalse(sample["comparable"])
        self.assertEqual(sample["unknown_reason"], "CENSORED_SOURCE")
        self.assertFalse(result["result"]["source_observation_created"])

    def test_contradiction_is_preserved_not_averaged_away(self):
        result = self.evaluate(
            samples=[
                self.sample(
                    status="CONTRADICTORY",
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "RESIDUALS_TRACKED_WITH_CONTRADICTIONS",
        )
        self.assertEqual(
            result["status"],
            "TRACKED_CONTRADICTIONS_PRESERVED",
        )
        self.assertEqual(result["contradiction_sample_count"], 1)
        self.assertTrue(result["result"]["sample_results"][0]["contradictory"])
        self.assertTrue(result["metadata"]["contradictions_preserved"])

    def test_historical_only_samples_do_not_self_promote_live(self):
        result = self.evaluate(
            samples=[self.sample(runtime_eligible=False)]
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_RESIDUAL_RECEIPT_ONLY",
        )
        self.assertEqual(result["status"], "HISTORICAL_ONLY")
        self.assertEqual(result["historical_sample_count"], 1)
        self.assertFalse(
            result["metadata"]["historical_residual_self_promotes_live"]
        )

    def test_mixed_historical_and_live_samples_remain_visible(self):
        result = self.evaluate(
            samples=[
                self.sample(runtime_eligible=False),
                self.sample(
                    sample_id="live",
                    observed=4.25,
                    source_ref="timeline:live",
                ),
            ]
        )
        self.assertEqual(result["result_state"], "RESIDUALS_TRACKED_NONZERO")
        self.assertEqual(result["historical_sample_count"], 1)
        self.assertEqual(result["comparable_sample_count"], 2)

    def test_residual_is_sensor_diagnostic_not_dyad_or_permission(self):
        metadata = self.evaluate()["metadata"]
        self.assertTrue(metadata["residual_is_sensor_diagnostic"])
        for key in (
            "residual_is_dyad_judgment",
            "residual_is_source_observation",
            "residual_is_permission_uncertainty",
            "residual_implies_hidden_state",
            "residual_implies_selection",
            "residual_implies_enactment",
            "residual_implies_consent",
        ):
            self.assertFalse(metadata[key])

    def test_residual_magnitude_grants_no_motion_or_promotion_authority(self):
        result = self.evaluate(
            samples=[self.sample(observed=1000004.0)]
        )
        self.assertFalse(
            result["metadata"]["residual_magnitude_can_unfreeze_calibration"]
        )
        self.assertFalse(
            result["metadata"]["residual_magnitude_can_promote_calibration"]
        )
        self.assertFalse(result["candidate_staged"])
        self.assertFalse(result["center_mutated"])
        self.assertFalse(result["thresholds_mutated"])
        self.assertFalse(result["wall_mutated"])
        self.assertFalse(result["profile_promoted"])

    def test_source_tier_is_preserved_and_output_is_tier3(self):
        result = self.evaluate(
            samples=[self.sample(source_tier="tier2")]
        )
        self.assertEqual(result["sample_history"][0]["source_tier"], "tier2")
        self.assertEqual(result["metadata"]["output_source_tier"], "tier3")
        self.assertFalse(
            result["metadata"]["derived_output_can_upgrade_source_tier"]
        )

    def test_bad_sample_validation_fails_closed(self):
        bad = self.sample()
        bad["predicted"] = float("inf")
        with self.assertRaisesRegex(ValueError, "finite"):
            self.evaluate(samples=[bad])
        bad = self.sample()
        bad["runtime_eligible"] = "yes"
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(samples=[bad])
        bad = self.sample(source_tier="tier9")
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(samples=[bad])
        bad = self.sample()
        bad["observation_status"] = "GUESSED"
        with self.assertRaisesRegex(ValueError, "observation_status"):
            self.evaluate(samples=[bad])

    def test_negative_tolerance_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            self.evaluate(
                samples=[self.sample(tolerance=-1)]
            )

    def test_status_and_values_must_be_coherent(self):
        with self.assertRaisesRegex(ValueError, "requires predicted and observed"):
            self.evaluate(
                samples=[
                    self.sample(
                        observed=None,
                        status="OBSERVED",
                    )
                ]
            )
        with self.assertRaisesRegex(ValueError, "at least one missing"):
            self.evaluate(
                samples=[
                    self.sample(
                        status="MISSING",
                    )
                ]
            )

    def test_conflicting_duplicate_sample_id_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            self.evaluate(
                samples=[
                    self.sample(),
                    self.sample(observed=5.0),
                ]
            )

    def test_equivalent_duplicate_sample_is_deduped_within_history(self):
        sample = self.sample()
        result = self.evaluate(samples=[sample, dict(sample)])
        self.assertEqual(len(result["sample_history"]), 1)
        self.assertEqual(result["comparable_sample_count"], 1)

    def test_source_lineage_guards_fail_closed(self):
        wrong_kind = self.make_lineage(
            version="LT-RS-CAL-WRONG",
            source_kind="manual_calibration",
            revision="b",
        )
        with self.assertRaisesRegex(ValueError, "not Learning Thor"):
            self.evaluate(lineage_id=wrong_kind["lineage_id"])

        draft = self.make_lineage(
            version="LT-RS-CAL-DRAFT",
            source_status="DRAFT",
            legacy_promoted=False,
            revision="c",
        )
        with self.assertRaisesRegex(ValueError, "status is not promoted"):
            self.evaluate(lineage_id=draft["lineage_id"])

    def test_write_rule_drift_fails_closed(self):
        rules = dict(REQUIRED_WRITE_RULES)
        rules["promote_only_after_validation"] = False
        lineage = self.make_lineage(
            version="LT-RS-CAL-BAD-RULE",
            write_rules=rules,
            revision="d",
        )
        with self.assertRaisesRegex(ValueError, "write rule mismatch"):
            self.evaluate(lineage_id=lineage["lineage_id"])

    def test_wrong_relation_lineage_fails_closed(self):
        other = self.store.create_relation(
            person_a_id="person-c",
            person_b_id="person-d",
            label="Other",
        )
        with self.assertRaisesRegex(ValueError, "does not belong"):
            self.engine.evaluate(
                relation_id=other["relation_id"],
                source_lineage_id=self.lineage["lineage_id"],
                sample_history=[self.sample()],
            )

    def test_adjacent_calibration_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_137_freeze_policy_implemented_here",
            "cap_138_center_hold_implemented_here",
            "cap_139_confidence_strengthening_implemented_here",
            "cap_197_candidate_staging_implemented_here",
            "cap_198_historical_replay_validation_implemented_here",
            "cap_199_append_only_promotion_implemented_here",
        ):
            self.assertFalse(metadata[key])

    def test_no_authoritative_mutation_occurs(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "evaluation_mutates_source_evidence",
            "evaluation_mutates_wall_state",
            "evaluation_mutates_center",
            "evaluation_mutates_thresholds",
            "evaluation_mutates_calibration_overlay",
            "evaluation_promotes_calibration_profile",
            "evaluation_stages_candidate",
        ):
            self.assertFalse(metadata[key])

    def test_equivalent_request_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_sample_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            samples=[
                self.sample(
                    observed=5.0,
                    source_ref="timeline:changed",
                )
            ]
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

    def test_tamper_detection_blocks_deduped_readback(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE calibration_residual_evaluations
                SET result_state='TAMPERED'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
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
                FROM calibration_residual_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["sample_history"][0]["observed"] = 999.0
            con.execute(
                """
                UPDATE calibration_residual_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("sample_history_mismatch", verification["errors"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_list_and_required_identity_validation(self):
        item = self.evaluate()
        items = self.engine.list_evaluations(self.relation_id)
        self.assertIn(
            item["evaluation_id"],
            [entry["evaluation_id"] for entry in items],
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                source_lineage_id=self.lineage["lineage_id"],
                sample_history=[self.sample()],
            )

    def test_authority_partition_is_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(
            metadata["primary_authority_law"],
            PRIMARY_AUTHORITY_LAW,
        )
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(metadata["owner"], "Calibration/Residual Model")


if __name__ == "__main__":
    unittest.main()
