import unittest
from itertools import product

from services.relational.msc_explicit_availability_declarations import classify_explicit_declarations
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    EXPLICIT_DECLARATIONS_ERROR, explicit_declarations_provenance,
    require_offline_ui_telemetry,
)


class ExplicitAvailabilityDeclarationsTests(unittest.TestCase):
    def test_independent_axes_all_nine_combinations(self):
        values = ("declared_yes", "declared_no", "unknown")
        for availability, willingness in product(values, repeat=2):
            with self.subTest(availability=availability, willingness=willingness):
                result = classify_explicit_declarations({
                    "availability_declaration": availability,
                    "willingness_declaration": willingness})
                self.assertEqual(result["availability_declaration"], availability)
                self.assertEqual(result["willingness_declaration"], willingness)
                self.assertFalse(result["permission_to_proceed"])

    def test_missing_values_stay_unknown(self):
        for data in ({}, {"availability_declaration": None}):
            result = classify_explicit_declarations(data)
            self.assertEqual(result["availability_declaration"], "unknown")
            self.assertEqual(result["willingness_declaration"], "unknown")
        result = classify_explicit_declarations({"availability_declaration": "declared_no"})
        self.assertEqual(result["willingness_declaration"], "unknown")

    def test_invalid_categories(self):
        for value in ("busy", "maybe later", "yes", True, [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                classify_explicit_declarations({"willingness_declaration": value})

    def test_reject_behavior_and_identity_inputs(self):
        for field in ("later_reinitiated", "modality_substituted", "deferred_language",
                      "accepted_now", "text", "person_id", "history", "source_ref"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                classify_explicit_declarations({field: True})

    def test_no_inference_or_authority(self):
        result = classify_explicit_declarations({
            "availability_declaration": "declared_yes",
            "willingness_declaration": "declared_yes"})
        for key in ("identity_bound", "source_authenticity_verified",
                    "underlying_willingness_inferred", "consent_inferred",
                    "permission_to_proceed", "later_followthrough_reclassified",
                    "source_tier_promoted", "live_runtime_eligible",
                    "eligible_for_relational_evidence", "moves_relational_state",
                    "moves_wall_state", "moves_gate_state", "moves_calibration_state"):
            self.assertFalse(result[key])

    def test_explicit_provenance_blocked(self):
        self.assertTrue(explicit_declarations_provenance("explicit_availability_declarations"))
        self.assertTrue(explicit_declarations_provenance(provenance={
            "metadata": {"schema": "MSC-EXPLICIT-AVAILABILITY-DECLARATIONS-1.0"}}))
        self.assertFalse(explicit_declarations_provenance(provenance={"text": "availability"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, EXPLICIT_DECLARATIONS_ERROR):
                fn({"explicit_availability_declarations": {}})
        with self.assertRaisesRegex(ValueError, EXPLICIT_DECLARATIONS_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {
                "explicit_availability_declarations": {}}})


if __name__ == "__main__":
    unittest.main()
