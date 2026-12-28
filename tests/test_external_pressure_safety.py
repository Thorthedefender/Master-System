"""CAP-352: explicit first-person safety declarations are not clearance."""
import unittest
from services.relational.msc_pressure_safety_guards import review_external_pressure_safety


class ExternalPressureSafetyTests(unittest.TestCase):
    def test_positive_safety_flag(self):
        for kwargs in ({"self_reported_pressure": True},
                       {"self_reported_boundary_pushing": True},
                       {"self_reported_pressure": False, "self_reported_boundary_pushing": True}):
            self.assertEqual(review_external_pressure_safety(**kwargs)["external_pressure_status"],
                             "STOP_AND_RESPECT_BOUNDARIES")

    def test_missing(self):
        for kwargs in ({}, {"self_reported_pressure": False},
                       {"self_reported_boundary_pushing": False}):
            self.assertEqual(review_external_pressure_safety(**kwargs)["external_pressure_status"],
                             "UNKNOWN_NO_DATA")

    def test_negative_not_clearance(self):
        r = review_external_pressure_safety(self_reported_pressure=False,
                                            self_reported_boundary_pushing=False)
        self.assertEqual(r["external_pressure_status"], "NO_PRESSURE_REPORTED_NOT_CLEARANCE")
        self.assertIs(r["pressure_absence_verified"], False)

    def test_invalid(self):
        for value in (1, "false", [], 0):
            with self.assertRaises(ValueError):
                review_external_pressure_safety(self_reported_pressure=value)

    def test_no_authority(self):
        for pressure in (None, True, False):
            for pushing in (None, True, False):
                r = review_external_pressure_safety(self_reported_pressure=pressure,
                                                    self_reported_boundary_pushing=pushing)
                for key in ("permission_granted", "consent_inferred", "gate_reopened",
                            "personal_state_inferred", "independent_verification",
                            "source_evidence", "state_mutation", "numeric_load_computed"):
                    self.assertIs(r[key], False)
