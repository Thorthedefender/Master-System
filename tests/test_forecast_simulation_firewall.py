import tempfile
import unittest
from pathlib import Path

from services.relational.msc_forecast_simulation_firewall import (
    ERROR,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    ForecastSimulationFirewallEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class ForecastSimulationFirewallEngineTests(unittest.TestCase):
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
        self.engine = ForecastSimulationFirewallEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def evaluate(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "request_id": "fw-1",
            "object_type": "SIMULATION",
            "authority": "SIMULATOR_SANDBOX",
            "object_ref": "rel-sim-fixture",
            "object_schema": "MSC-RELATIONAL-SIMULATOR-2.2",
            "note": "Representative C08/C11 firewall request.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.evaluate(**values)

    def test_simulation_is_confined_to_simulation_surface(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["object_type"], "SIMULATION")
        self.assertEqual(item["authority"], "SIMULATOR_SANDBOX")
        self.assertEqual(item["canonical_surface"], "SIMULATION_REPORT")
        self.assertTrue(item["result"]["sandbox"])
        self.assertTrue(item["result"]["may_render_as_simulation"])
        self.assertFalse(item["result"]["may_render_as_forecast"])
        self.assertTrue(item["verification"]["ok"])

    def test_forecast_is_confined_to_forecast_surface(self):
        item = self.evaluate(
            request_id="fw-forecast",
            object_type="FORECAST",
            authority="FORECAST",
            object_ref="forecast-fixture",
            object_schema="MSC-FROZEN-DAILY-FORECAST-1.0",
        )
        self.assertEqual(item["object_type"], "FORECAST")
        self.assertEqual(item["authority"], "FORECAST")
        self.assertEqual(item["canonical_surface"], "FORECAST_REPORT")
        self.assertFalse(item["result"]["sandbox"])
        self.assertTrue(item["result"]["may_render_as_forecast"])
        self.assertFalse(item["result"]["may_render_as_simulation"])

    def test_source_capability_metadata_is_cap195(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-195")
        self.assertEqual(metadata["audit_unit"], "LT-AUDIT-MIG-195")
        self.assertEqual(
            metadata["input_contract"],
            "EXPLICIT_OBJECT_TYPE_PLUS_AUTHORITY",
        )

    def test_simulation_cannot_be_relabelled_as_forecast(self):
        with self.assertRaisesRegex(ValueError, "cannot be relabelled"):
            self.evaluate(
                object_type="FORECAST",
                authority="FORECAST",
                object_schema="MSC-RELATIONAL-SIMULATOR-2.2",
            )

    def test_forecast_cannot_be_relabelled_as_simulation(self):
        with self.assertRaisesRegex(ValueError, "cannot be relabelled"):
            self.evaluate(
                object_type="SIMULATION",
                authority="SIMULATOR_SANDBOX",
                object_schema="MSC-FROZEN-DAILY-FORECAST-1.0",
            )

    def test_seven_day_forecast_schema_is_recognized(self):
        item = self.evaluate(
            request_id="fw-seven",
            object_type="FORECAST",
            authority="FORECAST",
            object_schema="MSC-FROZEN-SEVEN-DAY-FORECAST-1.0",
        )
        self.assertTrue(item["schema_domain_verified"])
        self.assertTrue(item["result"]["schema_domain_verified"])

    def test_long_range_forecast_schema_is_recognized(self):
        item = self.evaluate(
            request_id="fw-long",
            object_type="FORECAST",
            authority="FORECAST",
            object_schema="MSC-FROZEN-LONG-RANGE-FORECAST-1.0",
        )
        self.assertTrue(item["schema_domain_verified"])

    def test_unknown_schema_does_not_determine_type(self):
        item = self.evaluate(
            request_id="fw-unknown-schema",
            object_schema="MSC-FUTURE-SIMULATOR-3.0",
        )
        self.assertEqual(item["object_type"], "SIMULATION")
        self.assertFalse(item["schema_domain_verified"])
        self.assertFalse(item["result"]["schema_domain_verified"])
        self.assertFalse(
            item["metadata"]["schema_name_is_type_authority"]
        )

    def test_missing_schema_can_still_use_explicit_type_authority(self):
        item = self.evaluate(
            request_id="fw-no-schema",
            object_schema=None,
        )
        self.assertEqual(item["object_type"], "SIMULATION")
        self.assertFalse(item["schema_domain_verified"])

    def test_simulator_alias_normalizes_to_simulation(self):
        item = self.evaluate(
            request_id="fw-sim-alias",
            object_type="SIMULATOR",
            authority="SIMULATOR",
        )
        self.assertEqual(item["object_type"], "SIMULATION")
        self.assertEqual(item["authority"], "SIMULATOR_SANDBOX")

    def test_sandbox_alias_normalizes_to_simulation(self):
        item = self.evaluate(
            request_id="fw-sandbox-alias",
            object_type="SANDBOX",
            authority="SANDBOX",
        )
        self.assertEqual(item["object_type"], "SIMULATION")
        self.assertEqual(item["authority"], "SIMULATOR_SANDBOX")

    def test_forecast_authority_mismatch_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "authority mismatch"):
            self.evaluate(
                object_type="FORECAST",
                authority="SIMULATOR",
                object_schema="MSC-FROZEN-DAILY-FORECAST-1.0",
            )

    def test_simulation_authority_mismatch_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "authority mismatch"):
            self.evaluate(
                object_type="SIMULATION",
                authority="FORECAST",
            )

    def test_prediction_is_delegated_to_cap194(self):
        with self.assertRaisesRegex(ValueError, "CAP-194"):
            self.evaluate(object_type="PREDICTION")

    def test_ambiguous_type_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "explicit FORECAST"):
            self.evaluate(object_type="FORECAST_OR_SIMULATION")

    def test_object_type_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(object_type="")

    def test_authority_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(authority="")

    def test_relation_id_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(relation_id="")

    def test_request_id_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(request_id="")

    def test_unknown_relation_is_rejected(self):
        with self.assertRaises(KeyError):
            self.evaluate(relation_id="missing-relation")

    def test_simulation_cannot_be_called_observation_or_evidence(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["may_be_called_observation"])
        self.assertFalse(result["may_be_called_source_evidence"])
        self.assertFalse(result["may_enter_live_wall_as_evidence"])

    def test_simulation_cannot_be_called_consent_or_selection(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["may_be_called_consent"])
        self.assertFalse(result["may_be_called_selection"])

    def test_simulation_frequencies_are_not_behavior_or_consent_probabilities(self):
        result = self.evaluate()["result"]
        self.assertFalse(
            result["simulation_frequency_is_behavior_probability"]
        )
        self.assertFalse(
            result["simulation_frequency_is_consent_probability"]
        )
        self.assertFalse(
            result["simulation_frequency_is_hidden_desire_probability"]
        )
        self.assertFalse(
            result["simulation_frequency_is_forecast_probability"]
        )

    def test_model_output_cannot_override_gate_evidence(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["model_output_can_override_gate_evidence"])

    def test_model_output_cannot_move_formal_state(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["model_output_can_move_formal_state"])

    def test_output_is_model_derived_not_source_evidence(self):
        item = self.evaluate()
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertFalse(
            item["authority_firewall"]["output_is_source_evidence"]
        )

    def test_firewall_does_not_mutate_relational_authority(self):
        authority = self.evaluate()["authority_firewall"]
        self.assertFalse(authority["output_moves_formal_state"])
        self.assertFalse(authority["output_mutates_source_state"])
        self.assertFalse(authority["output_mutates_live_state"])
        self.assertFalse(authority["output_mutates_counterpart_state"])
        self.assertFalse(authority["output_mutates_relationship_state"])
        self.assertFalse(authority["output_mutates_relationship_wall"])
        self.assertFalse(authority["output_mutates_gates"])
        self.assertFalse(authority["output_mutates_consent"])
        self.assertFalse(authority["output_mutates_selection"])
        self.assertFalse(authority["output_mutates_calibration"])
        self.assertFalse(authority["output_executes_behavior"])

    def test_equivalent_firewall_request_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertEqual(first["receipt_id"], second["receipt_id"])
        self.assertTrue(second["deduplicated"])

    def test_same_request_changed_type_is_rejected(self):
        self.evaluate()
        with self.assertRaisesRegex(ValueError, "different frozen"):
            self.evaluate(
                object_type="FORECAST",
                authority="FORECAST",
                object_schema="MSC-FROZEN-DAILY-FORECAST-1.0",
            )

    def test_same_request_changed_authority_is_rejected_before_rewrite(self):
        self.evaluate()
        with self.assertRaisesRegex(ValueError, "authority mismatch"):
            self.evaluate(authority="FORECAST")

    def test_same_request_changed_note_is_rejected(self):
        self.evaluate(note="first")
        with self.assertRaisesRegex(ValueError, "different frozen"):
            self.evaluate(note="second")

    def test_latest_and_list_filter_by_object_type(self):
        simulation = self.evaluate()
        self.evaluate(
            request_id="fw-filter-forecast",
            object_type="FORECAST",
            authority="FORECAST",
            object_schema="MSC-FROZEN-DAILY-FORECAST-1.0",
        )
        latest = self.engine.latest_receipt(
            self.relation_id,
            object_type="SIMULATION",
        )
        items = self.engine.list_receipts(
            self.relation_id,
            object_type="SIMULATION",
        )
        self.assertEqual(latest["receipt_id"], simulation["receipt_id"])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["object_type"], "SIMULATION")

    def test_readback_detects_object_type_tamper(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_simulation_firewall_receipts
                SET object_type='FORECAST'
                WHERE receipt_id=?
                """,
                (item["receipt_id"],),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("object_type_mismatch", verification["errors"])

    def test_readback_detects_authority_tamper(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_simulation_firewall_receipts
                SET authority='FORECAST'
                WHERE receipt_id=?
                """,
                (item["receipt_id"],),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("authority_mismatch", verification["errors"])
        self.assertIn(
            "stored_authority_contract_mismatch",
            verification["errors"],
        )

    def test_readback_detects_surface_tamper(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_simulation_firewall_receipts
                SET canonical_surface='FORECAST_REPORT'
                WHERE receipt_id=?
                """,
                (item["receipt_id"],),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "canonical_surface_mismatch",
            verification["errors"],
        )
        self.assertIn(
            "simulation_surface_mismatch",
            verification["errors"],
        )

    def test_readback_detects_manifest_hash_tamper(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_simulation_firewall_receipts
                SET source_manifest_sha256='tampered'
                WHERE receipt_id=?
                """,
                (item["receipt_id"],),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_readback_detects_firewall_status_tamper(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_simulation_firewall_receipts
                SET firewall_status='BYPASS'
                WHERE receipt_id=?
                """,
                (item["receipt_id"],),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("firewall_status_mismatch", verification["errors"])

    def test_no_automatic_feature_registry_entry_is_required(self):
        self.assertFalse(
            self.evaluate()["metadata"][
                "automatic_feature_registry_entry_required"
            ]
        )


if __name__ == "__main__":
    unittest.main()
