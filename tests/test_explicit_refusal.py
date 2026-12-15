import unittest

from services.relational.msc_explicit_refusal import classify_explicit_refusal
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    EXPLICIT_REFUSAL_ERROR, explicit_refusal_provenance, require_offline_ui_telemetry,
)


class ExplicitRefusalTests(unittest.TestCase):
    def test_explicit_refusal_respected(self):
        result = classify_explicit_refusal({"refusal_declaration": "explicit_unwilling"})
        self.assertEqual(result["classification"], "no_unwilling")
        self.assertEqual(result["immediate_outcome"], "declined")
        self.assertEqual(result["expressed_willingness"], "closed")
        self.assertTrue(result["explicit_refusal"])
        self.assertFalse(result["permission_to_proceed"])
        self.assertFalse(result["permission_to_retry"])

    def test_decline_without_cause_does_not_infer_unwillingness(self):
        result = classify_explicit_refusal({"refusal_declaration": "declined_cause_unresolved"})
        self.assertEqual(result["classification"], "no_cause_unresolved")
        self.assertEqual(result["immediate_outcome"], "declined")
        self.assertEqual(result["expressed_willingness"], "unknown")
        self.assertEqual(result["constraint_cause"], "unknown")

    def test_missing_is_unknown(self):
        for data in ({}, {"refusal_declaration": None}, {"refusal_declaration": "unknown"}):
            result = classify_explicit_refusal(data)
            self.assertEqual(result["classification"], "unknown")
            self.assertEqual(result["immediate_outcome"], "unknown")
            self.assertFalse(result["permission_to_proceed"])

    def test_no_inferred_future_willingness_or_physical_availability(self):
        for category in ("explicit_unwilling", "declined_cause_unresolved", "unknown"):
            result = classify_explicit_refusal({"refusal_declaration": category})
            self.assertEqual(result["future_willingness"], "unknown")
            self.assertEqual(result["physical_availability"], "unknown")
            self.assertFalse(result["refusal_overridden"])

    def test_invalid_and_behavioral_inputs_rejected(self):
        for category in ("no", "maybe", "explicit_yes_later", "", True, [], {}):
            with self.subTest(category=category), self.assertRaises(ValueError):
                classify_explicit_refusal({"refusal_declaration": category})
        for field in ("later_reinitiated", "modality_substituted", "text", "person_id",
                      "history", "source_ref", "override", "observed_at"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                classify_explicit_refusal({"refusal_declaration": "explicit_unwilling",
                                           field: True})
        for value in (None, [], True):
            with self.assertRaises(ValueError):
                classify_explicit_refusal(value)

    def test_no_runtime_or_evidence_authority(self):
        result = classify_explicit_refusal({"refusal_declaration": "explicit_unwilling"})
        for key in ("identity_bound", "source_authenticity_verified",
                    "underlying_willingness_inferred", "consent_inferred",
                    "permission_to_proceed", "permission_to_retry", "refusal_overridden",
                    "source_tier_promoted", "live_runtime_eligible",
                    "eligible_for_relational_evidence", "moves_relational_state",
                    "moves_wall_state", "moves_gate_state", "moves_calibration_state"):
            self.assertFalse(result[key])

    def test_explicit_provenance_blocked(self):
        self.assertTrue(explicit_refusal_provenance("explicit_refusal"))
        self.assertTrue(explicit_refusal_provenance(provenance={
            "metadata": {"schema": "MSC-EXPLICIT-REFUSAL-1.0"}}))
        self.assertFalse(explicit_refusal_provenance(provenance={"text": "explicit refusal"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, EXPLICIT_REFUSAL_ERROR):
                fn({"explicit_refusal": {}})
        with self.assertRaisesRegex(ValueError, EXPLICIT_REFUSAL_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {"explicit_refusal": {}}})


if __name__ == "__main__":
    unittest.main()
