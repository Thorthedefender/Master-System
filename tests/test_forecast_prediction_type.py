import tempfile
import unittest
from pathlib import Path

from services.relational.msc_forecast_prediction_type import (
    ERROR,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    ForecastPredictionTypeEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class ForecastPredictionTypeEngineTests(unittest.TestCase):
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
        self.engine = ForecastPredictionTypeEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def classify(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "request_id": "req-1",
            "request_intent": "FORECAST",
            "forecast_horizon": "DAILY",
            "note": "Representative C11 request.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.classify(**values)

    def test_daily_forecast_routes_to_cap188(self):
        item = self.classify()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["canonical_type"], "FORECAST")
        self.assertEqual(item["subtype"], "DAILY_FORECAST")
        self.assertEqual(item["forecast_horizon"], "DAILY")
        self.assertEqual(
            item["target_source_capability"],
            "CAP-188",
        )
        self.assertEqual(
            item["target_schema"],
            "MSC-FROZEN-DAILY-FORECAST-1.0",
        )
        self.assertTrue(item["verification"]["ok"])

    def test_seven_day_forecast_routes_to_cap189(self):
        item = self.classify(
            request_id="req-seven",
            forecast_horizon="SEVEN_DAY",
        )
        self.assertEqual(item["subtype"], "SEVEN_DAY_FORECAST")
        self.assertEqual(item["target_source_capability"], "CAP-189")

    def test_seven_day_alias_is_normalized(self):
        item = self.classify(
            request_id="req-seven-alias",
            forecast_horizon="7-day",
        )
        self.assertEqual(item["forecast_horizon"], "SEVEN_DAY")
        self.assertEqual(item["subtype"], "SEVEN_DAY_FORECAST")

    def test_long_range_forecast_routes_to_cap190(self):
        item = self.classify(
            request_id="req-long",
            forecast_horizon="LONG_RANGE",
        )
        self.assertEqual(item["subtype"], "LONG_RANGE_FORECAST")
        self.assertEqual(item["target_source_capability"], "CAP-190")
        self.assertEqual(
            item["target_schema"],
            "MSC-FROZEN-LONG-RANGE-FORECAST-1.0",
        )

    def test_prediction_routes_to_cap191(self):
        item = self.classify(
            request_id="req-pred",
            request_intent="PREDICTION",
            forecast_horizon=None,
        )
        self.assertEqual(item["canonical_type"], "PREDICTION")
        self.assertEqual(item["subtype"], "PREDICTION_EXPERIMENT")
        self.assertIsNone(item["forecast_horizon"])
        self.assertEqual(item["target_source_capability"], "CAP-191")
        self.assertEqual(
            item["target_schema"],
            "MSC-PREDICTION-REGISTER-1.0",
        )

    def test_source_capability_metadata_is_cap194(self):
        metadata = self.classify()["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-194")
        self.assertEqual(metadata["audit_unit"], "LT-AUDIT-MIG-194")
        self.assertEqual(
            metadata["input_contract"],
            "EXPLICIT_REQUEST_INTENT",
        )

    def test_forecast_and_prediction_are_not_equivalent(self):
        forecast = self.classify()
        prediction = self.classify(
            request_id="req-pred-separate",
            request_intent="PREDICTION",
            forecast_horizon=None,
        )
        self.assertFalse(forecast["result"]["forecast_is_prediction"])
        self.assertFalse(prediction["result"]["prediction_is_forecast"])
        self.assertNotEqual(
            forecast["canonical_type"],
            prediction["canonical_type"],
        )
        self.assertNotEqual(
            forecast["target_schema"],
            prediction["target_schema"],
        )

    def test_forecast_definition_is_horizon_bound_outlook(self):
        result = self.classify()["result"]
        self.assertEqual(
            result["definition"],
            "horizon-bound model outlook/report",
        )
        self.assertEqual(
            result["required_downstream_contract"],
            "state at cutoff + explicit model forecast output",
        )

    def test_prediction_definition_is_preregistered_experiment(self):
        result = self.classify(
            request_id="req-pred-contract",
            request_intent="PREDICTION",
            forecast_horizon=None,
        )["result"]
        self.assertEqual(
            result["definition"],
            "preregistered falsifiable prediction experiment",
        )
        self.assertEqual(
            result["required_downstream_contract"],
            "claim + cutoff + hit/miss falsifier",
        )

    def test_request_intent_is_not_inferred_from_keywords(self):
        item = self.classify(
            note="This text says prediction many times.",
        )
        self.assertEqual(item["canonical_type"], "FORECAST")
        self.assertFalse(
            item["metadata"]["request_intent_inferred_from_keywords"]
        )
        self.assertFalse(
            item["result"]["request_intent_inferred_from_keywords"]
        )

    def test_request_intent_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.classify(request_intent="")

    def test_ambiguous_request_intent_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "explicit FORECAST"):
            self.classify(request_intent="forecast_or_prediction")

    def test_simulation_is_delegated_to_cap195(self):
        with self.assertRaisesRegex(ValueError, "CAP-195"):
            self.classify(request_intent="SIMULATION")

    def test_forecast_requires_horizon(self):
        with self.assertRaisesRegex(ValueError, "forecast_horizon"):
            self.classify(forecast_horizon=None)

    def test_invalid_forecast_horizon_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "forecast_horizon"):
            self.classify(forecast_horizon="MONTHLY")

    def test_prediction_rejects_forecast_horizon(self):
        with self.assertRaisesRegex(
            ValueError,
            "do not accept forecast_horizon",
        ):
            self.classify(
                request_intent="PREDICTION",
                forecast_horizon="DAILY",
            )

    def test_relation_id_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.classify(relation_id="")

    def test_request_id_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.classify(request_id="")

    def test_unknown_relation_is_rejected(self):
        with self.assertRaises(KeyError):
            self.classify(relation_id="missing-relation")

    def test_output_is_model_derived_not_source_evidence(self):
        item = self.classify()
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertFalse(
            item["authority"]["type_decision_is_source_evidence"]
        )

    def test_type_decision_does_not_mutate_relational_authority(self):
        authority = self.classify()["authority"]
        self.assertFalse(authority["type_decision_moves_formal_state"])
        self.assertFalse(authority["type_decision_mutates_source_state"])
        self.assertFalse(authority["type_decision_mutates_live_state"])
        self.assertFalse(
            authority["type_decision_mutates_counterpart_state"]
        )
        self.assertFalse(
            authority["type_decision_mutates_relationship_state"]
        )
        self.assertFalse(
            authority["type_decision_mutates_relationship_wall"]
        )
        self.assertFalse(authority["type_decision_mutates_gates"])
        self.assertFalse(authority["type_decision_mutates_consent"])
        self.assertFalse(authority["type_decision_mutates_calibration"])
        self.assertFalse(authority["type_decision_executes_behavior"])

    def test_equivalent_type_decision_deduplicates(self):
        first = self.classify()
        second = self.classify()
        self.assertEqual(first["decision_id"], second["decision_id"])
        self.assertTrue(second["deduplicated"])

    def test_same_request_id_changed_intent_is_rejected(self):
        self.classify()
        with self.assertRaisesRegex(ValueError, "different frozen"):
            self.classify(
                request_intent="PREDICTION",
                forecast_horizon=None,
            )

    def test_same_request_id_changed_horizon_is_rejected(self):
        self.classify()
        with self.assertRaisesRegex(ValueError, "different frozen"):
            self.classify(forecast_horizon="LONG_RANGE")

    def test_same_request_id_changed_note_is_rejected(self):
        self.classify(note="first")
        with self.assertRaisesRegex(ValueError, "different frozen"):
            self.classify(note="second")

    def test_latest_and_list_filter_by_request_intent(self):
        forecast = self.classify()
        self.classify(
            request_id="req-pred-filter",
            request_intent="PREDICTION",
            forecast_horizon=None,
        )
        latest = self.engine.latest_decision(
            self.relation_id,
            request_intent="FORECAST",
        )
        items = self.engine.list_decisions(
            self.relation_id,
            request_intent="FORECAST",
        )
        self.assertEqual(latest["decision_id"], forecast["decision_id"])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["request_intent"], "FORECAST")

    def test_readback_verification_detects_type_tamper(self):
        item = self.classify()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_prediction_type_decisions
                SET canonical_type='PREDICTION'
                WHERE decision_id=?
                """,
                (item["decision_id"],),
            )
        verification = self.engine.verify_decision(item["decision_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("canonical_type_mismatch", verification["errors"])

    def test_readback_verification_detects_target_route_tamper(self):
        item = self.classify()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_prediction_type_decisions
                SET target_route='/wrong'
                WHERE decision_id=?
                """,
                (item["decision_id"],),
            )
        verification = self.engine.verify_decision(item["decision_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("target_route_mismatch", verification["errors"])

    def test_readback_verification_detects_manifest_hash_tamper(self):
        item = self.classify()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_prediction_type_decisions
                SET source_manifest_sha256='tampered'
                WHERE decision_id=?
                """,
                (item["decision_id"],),
            )
        verification = self.engine.verify_decision(item["decision_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_cap195_remains_separate(self):
        item = self.classify()
        self.assertFalse(
            item["metadata"][
                "cap_195_simulation_firewall_implemented_here"
            ]
        )
        self.assertFalse(item["result"]["simulation_firewall_applied"])

    def test_no_automatic_feature_registry_entry_is_required(self):
        self.assertFalse(
            self.classify()["metadata"][
                "automatic_feature_registry_entry_required"
            ]
        )


if __name__ == "__main__":
    unittest.main()
