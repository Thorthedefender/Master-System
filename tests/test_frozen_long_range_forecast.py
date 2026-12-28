import tempfile
import unittest
from pathlib import Path

from services.relational.msc_frozen_long_range_forecast import (
    ERROR,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    FrozenLongRangeForecastEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class FrozenLongRangeForecastEngineTests(unittest.TestCase):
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
        self.engine = FrozenLongRangeForecastEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def snapshot(
        *,
        state=None,
        source_ref="C11:long-range-state-cutoff",
        source_tier="tier2",
        source_horizon="2026-09-17T08:00:00-05:00",
        observed_at="2026-09-17T07:30:00-05:00",
        available_to_engine_at="2026-09-17T07:45:00-05:00",
        contradictory=False,
    ):
        return {
            "source_available": True,
            "state": state
            or {
                "wall_state": "HOLD",
                "conversation_state": "ACTIVE",
            },
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "available_to_engine_at": available_to_engine_at,
            "contradictory": contradictory,
        }

    @staticmethod
    def output(
        *,
        summary="Long-range forecast remains within the frozen cutoff state.",
        claims=None,
        uncertainty="Model-derived uncertainty remains explicit.",
        confidence=None,
        model_id="learning-thor-long-range",
        model_version="c11",
    ):
        result = {
            "summary": summary,
            "claims": (
                [
                    {
                        "claim": "No source-backed reason to rewrite the cutoff state.",
                        "horizon": "LONG_RANGE",
                    }
                ]
                if claims is None
                else claims
            ),
            "uncertainty": uncertainty,
            "model_id": model_id,
            "model_version": model_version,
        }
        if confidence is not None:
            result["confidence"] = confidence
        return result

    def evaluate(
        self,
        *,
        forecast_start_date="2026-09-17",
        forecast_end_date="2026-10-16",
        cutoff="2026-09-17T08:00:00-05:00",
        state_at_cutoff=None,
        forecast_output=None,
        historical=False,
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            forecast_start_date=forecast_start_date,
            forecast_end_date=forecast_end_date,
            evidence_cutoff=cutoff,
            state_at_cutoff=(
                self.snapshot()
                if state_at_cutoff is None
                else state_at_cutoff
            ),
            forecast_output=(
                self.output()
                if forecast_output is None
                else forecast_output
            ),
            historical=historical,
        )

    def test_valid_long_range_forecast_is_frozen(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(
            item["result_state"],
            "FROZEN_LONG_RANGE_FORECAST",
        )
        self.assertEqual(item["status"], "FROZEN")
        self.assertTrue(
            item["result"]["forecast_output_frozen"]
        )

    def test_output_source_tier_is_model_derived(self):
        item = self.evaluate()
        self.assertEqual(
            item["output_source_tier"],
            OUTPUT_SOURCE_TIER,
        )
        self.assertEqual(
            item["result"]["output_source_tier"],
            OUTPUT_SOURCE_TIER,
        )

    def test_forecast_horizon_is_long_range(self):
        item = self.evaluate()
        self.assertEqual(
            item["result"]["forecast_horizon"],
            "LONG_RANGE",
        )

    def test_explicit_long_range_window_is_preserved(self):
        item = self.evaluate()
        self.assertEqual(item["forecast_start_date"], "2026-09-17")
        self.assertEqual(item["forecast_end_date"], "2026-10-16")
        self.assertEqual(
            item["result"]["forecast_start_date"],
            "2026-09-17",
        )
        self.assertEqual(
            item["result"]["forecast_end_date"],
            "2026-10-16",
        )
        self.assertEqual(item["result"]["forecast_window_days"], 30)
        self.assertTrue(item["result"]["forecast_window_inclusive"])

    def test_seven_day_window_is_rejected_as_not_long_range(self):
        with self.assertRaisesRegex(
            ValueError,
            "at least 8 inclusive days",
        ):
            self.evaluate(forecast_end_date="2026-09-23")

    def test_end_before_start_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "at least 8 inclusive days",
        ):
            self.evaluate(forecast_end_date="2026-09-16")

    def test_invalid_forecast_end_date_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(forecast_end_date="2026/10/16")

    def test_evidence_cutoff_is_locked(self):
        item = self.evaluate()
        self.assertTrue(
            item["result"]["evidence_cutoff_locked"]
        )
        self.assertTrue(
            item["result"]["state_at_cutoff_locked"]
        )

    def test_missing_state_is_explicit_unknown(self):
        item = self.evaluate(
            state_at_cutoff={"source_available": False},
        )
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_LONG_RANGE_FORECAST_BASIS",
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(
            item["result"]["forecast_output_frozen"]
        )

    def test_missing_model_output_is_explicit_unknown_partial(self):
        item = self.engine.evaluate(
            relation_id=self.relation_id,
            forecast_start_date="2026-09-17",
            forecast_end_date="2026-10-16",
            evidence_cutoff="2026-09-17T08:00:00-05:00",
            state_at_cutoff=self.snapshot(),
            forecast_output=None,
        )
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_LONG_RANGE_FORECAST_OUTPUT",
        )
        self.assertEqual(
            item["status"],
            "UNKNOWN_PARTIAL_DATA",
        )
        self.assertFalse(
            item["model_output_available"]
        )

    def test_contradictory_basis_is_preserved(self):
        item = self.evaluate(
            state_at_cutoff=self.snapshot(
                contradictory=True
            )
        )
        self.assertEqual(
            item["result_state"],
            "CONTRADICTORY_LONG_RANGE_FORECAST_BASIS",
        )
        self.assertEqual(
            item["status"],
            "CONTRADICTION_PRESERVED",
        )

    def test_late_basis_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "unavailable at evidence_cutoff",
        ):
            self.evaluate(
                state_at_cutoff=self.snapshot(
                    available_to_engine_at=(
                        "2026-09-17T08:01:00-05:00"
                    )
                )
            )

    def test_basis_at_exact_cutoff_is_allowed(self):
        item = self.evaluate(
            state_at_cutoff=self.snapshot(
                available_to_engine_at=(
                    "2026-09-17T08:00:00-05:00"
                )
            )
        )
        self.assertEqual(item["status"], "FROZEN")

    def test_historical_forecast_remains_historical(self):
        item = self.evaluate(historical=True)
        self.assertEqual(
            item["result_state"],
            "HISTORICAL_FROZEN_LONG_RANGE_FORECAST",
        )
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertTrue(item["historical"])
        self.assertFalse(
            item["metadata"][
                "historical_forecast_self_promotes_live"
            ]
        )

    def test_source_provenance_is_preserved(self):
        item = self.evaluate(
            state_at_cutoff=self.snapshot(
                source_ref="C11:fixture-source",
                source_tier="tier1",
            )
        )
        snapshot = item["state_at_cutoff"]
        self.assertEqual(
            snapshot["source_ref"],
            "C11:fixture-source",
        )
        self.assertEqual(snapshot["source_tier"], "tier1")

    def test_absent_confidence_is_not_invented(self):
        item = self.evaluate()
        self.assertIsNone(
            item["forecast_output"]["confidence"]
        )
        self.assertFalse(
            item["metadata"][
                "numeric_probability_invented_when_absent"
            ]
        )

    def test_explicit_confidence_is_preserved(self):
        item = self.evaluate(
            forecast_output=self.output(confidence=0.62)
        )
        self.assertEqual(
            item["forecast_output"]["confidence"],
            0.62,
        )

    def test_invalid_confidence_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "confidence"):
            self.evaluate(
                forecast_output=self.output(confidence=1.2)
            )

    def test_invalid_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                state_at_cutoff=self.snapshot(
                    source_tier="tier9"
                )
            )

    def test_invalid_forecast_start_date_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "forecast_start_date"):
            self.evaluate(forecast_start_date="09/17/2026")

    def test_naive_cutoff_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "timezone-aware",
        ):
            self.evaluate(cutoff="2026-09-17T08:00:00")

    def test_naive_available_time_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "timezone-aware",
        ):
            self.evaluate(
                state_at_cutoff=self.snapshot(
                    available_to_engine_at="2026-09-17T07:45:00"
                )
            )

    def test_available_state_requires_state_object(self):
        snapshot = self.snapshot()
        snapshot["state"] = None
        with self.assertRaisesRegex(
            ValueError,
            "requires state object",
        ):
            self.evaluate(state_at_cutoff=snapshot)

    def test_forecast_output_requires_summary(self):
        output = self.output()
        output["summary"] = ""
        with self.assertRaisesRegex(ValueError, "summary"):
            self.evaluate(forecast_output=output)

    def test_forecast_claims_must_be_list(self):
        output = self.output()
        output["claims"] = "not-a-list"
        with self.assertRaisesRegex(ValueError, "claims"):
            self.evaluate(forecast_output=output)

    def test_model_output_is_not_source_evidence(self):
        item = self.evaluate()
        self.assertFalse(
            item["result"]["model_output_is_source_evidence"]
        )
        self.assertFalse(
            item["metadata"]["output_is_source_evidence"]
        )

    def test_model_output_cannot_upgrade_source_tier(self):
        item = self.evaluate()
        self.assertFalse(
            item["result"][
                "forecast_output_upgrades_source_tier"
            ]
        )

    def test_forecast_does_not_mutate_source_or_live_state(self):
        item = self.evaluate()
        self.assertFalse(item["source_evidence_mutated"])
        self.assertFalse(item["live_state_mutated"])
        self.assertFalse(
            item["result"]["forecast_output_mutates_source_state"]
        )
        self.assertFalse(
            item["result"]["forecast_output_mutates_live_state"]
        )

    def test_forecast_does_not_mutate_relationship_authorities(self):
        item = self.evaluate()
        self.assertFalse(item["counterpart_state_mutated"])
        self.assertFalse(item["relationship_state_mutated"])
        self.assertFalse(item["relationship_wall_mutated"])
        self.assertFalse(item["gates_mutated"])
        self.assertFalse(item["consent_mutated"])
        self.assertFalse(item["calibration_mutated"])

    def test_forecast_does_not_execute_behavior(self):
        item = self.evaluate()
        self.assertFalse(item["automatic_behavior_executed"])
        self.assertFalse(
            item["result"]["forecast_output_executes_behavior"]
        )

    def test_future_outcome_cannot_rewrite_frozen_forecast(self):
        item = self.evaluate()
        self.assertFalse(
            item["result"][
                "future_outcome_used_to_rewrite_forecast"
            ]
        )
        self.assertFalse(
            item["metadata"][
                "future_outcome_rewrites_frozen_forecast"
            ]
        )

    def test_equivalent_request_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )

    def test_same_cutoff_changed_definition_is_rejected(self):
        self.evaluate()
        with self.assertRaisesRegex(
            ValueError,
            "different definition",
        ):
            self.evaluate(
                forecast_output=self.output(
                    summary="Changed frozen forecast."
                )
            )

    def test_new_cutoff_can_create_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            cutoff="2026-09-17T09:00:00-05:00"
        )
        self.assertNotEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )

    def test_latest_and_list_filter_by_forecast_start_date(self):
        first = self.evaluate()
        second = self.evaluate(
            forecast_start_date="2026-09-18",
            cutoff="2026-09-18T08:00:00-05:00",
            state_at_cutoff=self.snapshot(
                source_horizon="2026-09-18T08:00:00-05:00",
                observed_at="2026-09-18T07:30:00-05:00",
                available_to_engine_at="2026-09-18T07:45:00-05:00",
            ),
        )
        latest = self.engine.latest_evaluation(
            self.relation_id,
            forecast_start_date="2026-09-18",
        )
        self.assertEqual(
            latest["evaluation_id"],
            second["evaluation_id"],
        )
        items = self.engine.list_evaluations(
            self.relation_id,
            forecast_start_date="2026-09-17",
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(
            items[0]["evaluation_id"],
            first["evaluation_id"],
        )

    def test_latest_and_list_filter_by_forecast_end_date(self):
        first = self.evaluate()
        self.engine.evaluate(
            relation_id=self.relation_id,
            forecast_start_date="2026-09-17",
            forecast_end_date="2026-11-15",
            evidence_cutoff="2026-09-18T08:00:00-05:00",
            state_at_cutoff=self.snapshot(
                observed_at="2026-09-18T07:30:00-05:00",
                available_to_engine_at="2026-09-18T07:45:00-05:00",
            ),
            forecast_output=self.output(summary="Longer range."),
        )
        latest = self.engine.latest_evaluation(
            self.relation_id,
            forecast_end_date="2026-10-16",
        )
        items = self.engine.list_evaluations(
            self.relation_id,
            forecast_end_date="2026-10-16",
        )
        self.assertEqual(latest["evaluation_id"], first["evaluation_id"])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["forecast_end_date"], "2026-10-16")

    def test_readback_verification_detects_status_tamper(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE frozen_long_range_forecast_evaluations
                SET status='UNKNOWN_NO_DATA'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            item["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "status_mismatch",
            verification["errors"],
        )

    def test_readback_verification_detects_output_tamper(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE frozen_long_range_forecast_evaluations
                SET forecast_output_json='{}'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            item["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "forecast_output_manifest_mismatch",
            verification["errors"],
        )

    def test_scope_separation_metadata_is_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(
            metadata[
                "cap_188_daily_forecast_implemented_here"
            ]
        )
        self.assertFalse(
            metadata[
                "cap_189_seven_day_forecast_implemented_here"
            ]
        )
        self.assertFalse(
            metadata[
                "cap_191_prediction_register_implemented_here"
            ]
        )
        self.assertFalse(
            metadata[
                "cap_192_forecast_scoring_implemented_here"
            ]
        )
        self.assertFalse(
            metadata["automatic_feature_registry_entry_required"]
        )

    def test_downstream_presentation_cannot_redefine_forecast(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(
            metadata[
                "forecast_authority_downstream_presentation_can_redefine"
            ]
        )

    def test_automatic_feedback_into_source_state_is_disabled(self):
        item = self.evaluate()
        self.assertFalse(
            item["result"]["automatic_feedback_into_source_state"]
        )


if __name__ == "__main__":
    unittest.main()
