import unittest

from services.relational.msc_explicit_deferment import classify_explicit_deferment
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    EXPLICIT_DEFERMENT_ERROR, explicit_deferment_provenance, require_offline_ui_telemetry,
)


class ExplicitDefermentTests(unittest.TestCase):
    def test_explicit_later_declaration_is_not_permission(self):
        result = classify_explicit_deferment({"deferment_declaration": "explicit_yes_later"})
        self.assertEqual(result["classification"], "explicit_deferred_yes")
        self.assertEqual(result["immediate_availability"], "closed")
        self.assertEqual(result["future_willingness"], "unknown")
        self.assertFalse(result["permission_to_proceed"])
        self.assertFalse(result["permission_to_retry"])

    def test_not_now_preserves_uncertainty(self):
        result = classify_explicit_deferment({"deferment_declaration": "explicit_not_now"})
        self.assertEqual(result["classification"], "deferred_unresolved")
        self.assertEqual(result["immediate_availability"], "closed")
        self.assertEqual(result["constraint_cause"], "unknown")
        self.assertEqual(result["future_willingness"], "unknown")

    def test_missing_is_unknown(self):
        for data in ({}, {"deferment_declaration": None}, {"deferment_declaration": "unknown"}):
            result = classify_explicit_deferment(data)
            self.assertEqual(result["classification"], "unknown")
            self.assertEqual(result["immediate_availability"], "unknown")

    def test_invalid_and_unrelated_categories_rejected(self):
        for category in ("maybe later", "busy", "no_unwilling", "", True, [], {}):
            with self.subTest(category=category), self.assertRaises(ValueError):
                classify_explicit_deferment({"deferment_declaration": category})

    def test_behavioral_and_personal_inputs_rejected(self):
        for field in ("later_reinitiated", "modality_substituted", "apology", "text",
                      "person_id", "history", "source_ref", "observed_at"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                classify_explicit_deferment({"deferment_declaration": "explicit_not_now",
                                             field: True})

    def test_no_authority_for_any_category(self):
        for category in ("explicit_yes_later", "explicit_not_now", "unknown"):
            result = classify_explicit_deferment({"deferment_declaration": category})
            for key in ("identity_bound", "source_authenticity_verified",
                        "underlying_willingness_inferred", "consent_inferred",
                        "permission_to_proceed", "permission_to_retry",
                        "future_commitment_established", "later_followthrough_reclassified",
                        "source_tier_promoted", "live_runtime_eligible",
                        "eligible_for_relational_evidence", "moves_relational_state",
                        "moves_wall_state", "moves_gate_state", "moves_calibration_state"):
                self.assertFalse(result[key])

    def test_explicit_provenance_blocked(self):
        self.assertTrue(explicit_deferment_provenance("explicit_deferment"))
        self.assertTrue(explicit_deferment_provenance(provenance={
            "metadata": {"schema": "MSC-EXPLICIT-DEFERMENT-1.0"}}))
        self.assertFalse(explicit_deferment_provenance(provenance={"text": "explicit deferment"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, EXPLICIT_DEFERMENT_ERROR):
                fn({"explicit_deferment": {}})
        with self.assertRaisesRegex(ValueError, EXPLICIT_DEFERMENT_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {"explicit_deferment": {}}})


if __name__ == "__main__":
    unittest.main()
