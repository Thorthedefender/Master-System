import tempfile
import unittest
from pathlib import Path

from services.relational.msc_prediction_register import (
    ERROR,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    PredictionRegisterEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class PredictionRegisterEngineTests(unittest.TestCase):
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
        self.engine = PredictionRegisterEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def register(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "code": "P1",
            "title": "Naturalistic branch test",
            "prediction_text": (
                "If the current pattern continues, a naturalistic "
                "re-initiation may occur within the observation window."
            ),
            "evidence_cutoff": "2026-09-17T08:00:00-05:00",
            "hit_conditions": [
                "A naturalistic re-initiation is observed.",
                "The event occurs without prompting for the prediction.",
            ],
            "miss_conditions": [
                "The observation window closes without re-initiation.",
                "Only manufactured/probed behavior occurs.",
            ],
            "basis_event_ids": [],
            "observation_window": "2026-09-17 through 2026-09-24",
            "confidence": None,
            "naturalistic_only": True,
            "model_epoch": "learning-thor-migration",
            "source_ref": (
                "Predictions/"
                "Learning_Thor_Prediction_Register_2026-09-17.md"
            ),
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.register(**values)

    def test_valid_prediction_is_preregistered_open(self):
        item = self.register()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["result"]["state"], "OPEN")
        self.assertEqual(
            item["result"]["resolution_class"],
            "UNSCORED",
        )
        self.assertTrue(item["result"]["registered"])
        self.assertTrue(item["result"]["definition_frozen"])

    def test_source_capability_metadata_is_cap_191(self):
        metadata = self.register()["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-191")
        self.assertEqual(metadata["audit_unit"], "LT-AUDIT-MIG-191")
        self.assertEqual(
            metadata["input_contract"],
            "CLAIM_PLUS_CUTOFF_PLUS_FALSIFIER",
        )

    def test_claim_cutoff_and_falsifier_are_preserved(self):
        item = self.register()
        manifest = item["source_manifest"]
        self.assertEqual(manifest["code"], "P1")
        self.assertEqual(
            manifest["evidence_cutoff"],
            "2026-09-17T08:00:00-05:00",
        )
        self.assertEqual(len(manifest["falsifier"]["hit_conditions"]), 2)
        self.assertEqual(len(manifest["falsifier"]["miss_conditions"]), 2)

    def test_output_is_model_derived_not_observation(self):
        item = self.register()
        self.assertEqual(
            item["result"]["output_source_tier"],
            OUTPUT_SOURCE_TIER,
        )
        self.assertFalse(item["prediction_output_is_observation"])
        self.assertFalse(
            item["result"]["prediction_output_is_observation"]
        )

    def test_absent_confidence_is_not_invented(self):
        item = self.register()
        self.assertIsNone(item["confidence"])
        self.assertIsNone(item["source_manifest"]["confidence"])
        self.assertFalse(
            item["metadata"]["numeric_confidence_invented_when_absent"]
        )

    def test_explicit_confidence_is_preserved(self):
        item = self.register(confidence=0.62)
        self.assertEqual(item["confidence"], 0.62)
        self.assertEqual(item["source_manifest"]["confidence"], 0.62)

    def test_invalid_confidence_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.register(confidence=1.2)

    def test_boolean_confidence_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.register(confidence=True)

    def test_naturalistic_only_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.register(naturalistic_only=False)

    def test_hit_conditions_are_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.register(hit_conditions=[])

    def test_miss_conditions_are_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.register(miss_conditions=[])

    def test_blank_conditions_do_not_satisfy_falsifier(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.register(hit_conditions=[" ", ""])

    def test_timezone_aware_cutoff_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.register(evidence_cutoff="2026-09-17T08:00:00")

    def test_invalid_cutoff_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.register(evidence_cutoff="Sept 17 morning")

    def test_code_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.register(code="")

    def test_title_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.register(title="")

    def test_claim_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.register(prediction_text="")

    def test_equivalent_request_deduplicates(self):
        first = self.register()
        second = self.register()
        self.assertEqual(first["entry_id"], second["entry_id"])
        self.assertTrue(second["deduplicated"])

    def test_same_code_changed_claim_is_rejected(self):
        self.register()
        with self.assertRaisesRegex(ValueError, "different frozen definition"):
            self.register(prediction_text="Changed prediction.")

    def test_same_code_changed_falsifier_is_rejected(self):
        self.register()
        with self.assertRaisesRegex(ValueError, "different frozen definition"):
            self.register(hit_conditions=["Different hit."])

    def test_same_code_changed_cutoff_is_rejected(self):
        self.register()
        with self.assertRaisesRegex(ValueError, "different frozen definition"):
            self.register(
                evidence_cutoff="2026-09-17T09:00:00-05:00"
            )

    def test_different_codes_create_distinct_entries(self):
        first = self.register()
        second = self.register(
            code="P2",
            title="Second test",
            prediction_text="A second frozen claim.",
        )
        self.assertNotEqual(first["entry_id"], second["entry_id"])

    def test_source_ref_and_model_epoch_are_preserved(self):
        item = self.register()
        self.assertIn(
            "Learning_Thor_Prediction_Register_2026-09-17.md",
            item["source_ref"],
        )
        self.assertEqual(item["model_epoch"], "learning-thor-migration")

    def test_observation_window_is_optional(self):
        item = self.register(observation_window=None)
        self.assertIsNone(item["observation_window"])
        self.assertIsNone(
            item["source_manifest"]["observation_window"]
        )

    def test_prediction_does_not_mutate_relational_authorities(self):
        result = self.register()["result"]
        self.assertFalse(result["prediction_output_mutates_source_state"])
        self.assertFalse(result["prediction_output_mutates_live_state"])
        self.assertFalse(
            result["prediction_output_mutates_counterpart_state"]
        )
        self.assertFalse(
            result["prediction_output_mutates_relationship_state"]
        )
        self.assertFalse(
            result["prediction_output_mutates_relationship_wall"]
        )
        self.assertFalse(result["prediction_output_mutates_gates"])
        self.assertFalse(result["prediction_output_mutates_consent"])
        self.assertFalse(result["prediction_output_executes_behavior"])

    def test_scoring_is_not_owned_by_cap_191(self):
        item = self.register()
        self.assertFalse(item["result"]["outcome_scored"])
        self.assertFalse(
            item["metadata"]["cap_192_scoring_implemented_here"]
        )
        self.assertFalse(hasattr(self.engine, "score"))
        self.assertFalse(hasattr(self.engine, "close"))

    def test_scope_separation_for_later_capabilities_is_explicit(self):
        metadata = self.register()["metadata"]
        self.assertFalse(
            metadata["cap_193_forecast_error_learning_implemented_here"]
        )
        self.assertFalse(
            metadata["cap_194_type_separation_implemented_here"]
        )
        self.assertFalse(
            metadata["cap_195_simulation_firewall_implemented_here"]
        )

    def test_automatic_feature_registry_entry_is_not_required(self):
        self.assertFalse(
            self.register()["metadata"][
                "automatic_feature_registry_entry_required"
            ]
        )

    def test_latest_and_list_filter_by_code(self):
        first = self.register()
        self.register(
            code="P2",
            title="Second",
            prediction_text="Second claim.",
        )
        latest = self.engine.latest_entry(
            self.relation_id,
            code="P1",
        )
        items = self.engine.list_entries(
            self.relation_id,
            code="P1",
        )
        self.assertEqual(latest["entry_id"], first["entry_id"])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["code"], "P1")

    def test_readback_verification_passes_for_clean_entry(self):
        item = self.register()
        verification = self.engine.verify_entry(item["entry_id"])
        self.assertTrue(verification["ok"])
        self.assertEqual(verification["errors"], [])

    def test_readback_verification_detects_claim_tamper(self):
        item = self.register()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE prediction_register_entries
                SET claim_text='tampered'
                WHERE entry_id=?
                """,
                (item["entry_id"],),
            )
        verification = self.engine.verify_entry(item["entry_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("claim_text_mismatch", verification["errors"])

    def test_readback_verification_detects_confidence_tamper(self):
        item = self.register()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE prediction_register_entries
                SET confidence=0.9
                WHERE entry_id=?
                """,
                (item["entry_id"],),
            )
        verification = self.engine.verify_entry(item["entry_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("confidence_mismatch", verification["errors"])

    def test_readback_verification_detects_falsifier_tamper(self):
        item = self.register()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE prediction_register_entries
                SET hit_conditions_json='["tampered"]'
                WHERE entry_id=?
                """,
                (item["entry_id"],),
            )
        verification = self.engine.verify_entry(item["entry_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("hit_conditions_mismatch", verification["errors"])

    def test_unknown_relation_is_rejected(self):
        with self.assertRaises(KeyError):
            self.register(relation_id="missing-relation")

    def test_forecast_id_is_not_fabricated(self):
        item = self.register()
        self.assertIsNone(item["forecast_id"])
        self.assertEqual(item["prediction_id"], item["entry_id"])
        self.assertEqual(item["state"], "OPEN")


if __name__ == "__main__":
    unittest.main()
