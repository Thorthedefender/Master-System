"""CAP-354: independent pressure categories do not offset safety warnings."""
import unittest
from services.relational.msc_pressure_safety_guards import review_pressure_category_separation


class PressureCategorySeparationTests(unittest.TestCase):
    def test_internal_load_cannot_cancel_warning(self):
        for load in (None, False, True):
            for coherence in (None, False, True):
                r = review_pressure_category_separation(self_reported_boundary_pushing=True,
                    internal_load_reported=load, coherent_test_records_reported=coherence)
                self.assertEqual(r["external_pressure_status"], "STOP_AND_RESPECT_BOUNDARIES")
                self.assertIs(r["internal_load_offsets_safety_warning"], False)

    def test_independent_unknown(self):
        r = review_pressure_category_separation(internal_load_reported=True,
            coherent_test_records_reported=True)
        self.assertEqual(r["external_pressure_status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["internal_system_load_status"], "DECLARED_INTERNAL_SYSTEM_LOAD")
        r = review_pressure_category_separation(self_reported_pressure=True)
        self.assertEqual(r["external_pressure_status"], "STOP_AND_RESPECT_BOUNDARIES")
        self.assertEqual(r["internal_system_load_status"], "UNKNOWN_NO_DATA")

    def test_negative_declarations_not_clearance(self):
        r = review_pressure_category_separation(self_reported_pressure=False,
            self_reported_boundary_pushing=False, internal_load_reported=True,
            coherent_test_records_reported=True)
        self.assertEqual(r["external_pressure_status"], "NO_PRESSURE_REPORTED_NOT_CLEARANCE")
        self.assertIs(r["pressure_absence_verified"], False)
        self.assertIs(r["permission_granted"], False)

    def test_no_composite_score(self):
        r = review_pressure_category_separation()
        self.assertIsNone(r["combined_pressure_score"])
        self.assertIs(r["categories_independent"], True)

    def test_invalid(self):
        for key in ("self_reported_pressure", "self_reported_boundary_pushing",
                    "internal_load_reported", "coherent_test_records_reported"):
            with self.assertRaises(ValueError):
                review_pressure_category_separation(**{key: 1})

    def test_no_authority_or_propagation_inference(self):
        for flag in (None, True, False):
            r = review_pressure_category_separation(self_reported_pressure=flag,
                self_reported_boundary_pushing=flag, internal_load_reported=flag,
                coherent_test_records_reported=flag)
            self.assertEqual(r["diagnostic_propagation_status"], "UNKNOWN_NO_DATA")
            for key in ("permission_granted", "consent_inferred", "gate_reopened",
                        "personal_state_inferred", "independent_verification",
                        "source_evidence", "state_mutation"):
                self.assertIs(r[key], False)
