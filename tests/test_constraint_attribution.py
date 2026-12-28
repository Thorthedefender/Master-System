import unittest

from services.relational.msc_constraint_attribution import classify_constraint_attribution
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    CONSTRAINT_ATTRIBUTION_ERROR, constraint_attribution_provenance,
    require_offline_ui_telemetry,
)


class ConstraintAttributionTests(unittest.TestCase):
    def test_disclosed_claim_is_not_verified_cause(self):
        result = classify_constraint_attribution({"attribution": "self_disclosed"})
        self.assertEqual(result["classification"], "observed_disclosed")
        self.assertTrue(result["disclosure_declared"])
        self.assertFalse(result["observer_assumption_declared"])
        self.assertFalse(result["constraint_verified"])
        self.assertFalse(result["causality_established"])

    def test_observer_assumption_not_promoted(self):
        result = classify_constraint_attribution({"attribution": "observer_assumption"})
        self.assertEqual(result["classification"], "observer_derived_unverified")
        self.assertFalse(result["disclosure_declared"])
        self.assertTrue(result["observer_assumption_declared"])
        self.assertFalse(result["source_tier_promoted"])

    def test_missing_is_unknown(self):
        for data in ({}, {"attribution": None}, {"attribution": "unknown"}):
            result = classify_constraint_attribution(data)
            self.assertEqual(result["classification"], "not_established")
            self.assertFalse(result["disclosure_declared"])
            self.assertFalse(result["observer_assumption_declared"])

    def test_invalid_and_private_inputs_rejected(self):
        for category in ("verified", "busy", "", True, [], {}):
            with self.subTest(category=category), self.assertRaises(ValueError):
                classify_constraint_attribution({"attribution": category})
        for field in ("person_id", "constraint_details", "text", "history",
                      "source_ref", "location", "later_reinitiated", "verified"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                classify_constraint_attribution({"attribution": "self_disclosed", field: True})
        for value in (None, [], True):
            with self.assertRaises(ValueError):
                classify_constraint_attribution(value)

    def test_no_inference_or_permission_for_any_category(self):
        for category in ("self_disclosed", "observer_assumption", "unknown"):
            result = classify_constraint_attribution({"attribution": category})
            self.assertEqual(result["availability"], "unknown")
            self.assertEqual(result["willingness"], "unknown")
            for key in ("constraint_verified", "causality_established",
                        "constraint_details_retained", "identity_bound",
                        "source_authenticity_verified", "underlying_willingness_inferred",
                        "consent_inferred", "permission_to_proceed", "permission_to_retry",
                        "source_tier_promoted", "live_runtime_eligible",
                        "eligible_for_relational_evidence", "moves_relational_state",
                        "moves_wall_state", "moves_gate_state", "moves_calibration_state"):
                self.assertFalse(result[key])

    def test_explicit_provenance_blocked(self):
        self.assertTrue(constraint_attribution_provenance("constraint_attribution"))
        self.assertTrue(constraint_attribution_provenance(provenance={
            "metadata": {"schema": "MSC-CONSTRAINT-ATTRIBUTION-1.0"}}))
        self.assertFalse(constraint_attribution_provenance(provenance={
            "text": "constraint attribution"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, CONSTRAINT_ATTRIBUTION_ERROR):
                fn({"constraint_attribution": {}})
        with self.assertRaisesRegex(ValueError, CONSTRAINT_ATTRIBUTION_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {"constraint_attribution": {}}})


if __name__ == "__main__":
    unittest.main()
