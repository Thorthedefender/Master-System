"""CAP-452: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_extrapolation_guard as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        self.assertEqual(F(constant_acceleration_uncontrolled=False, damping_reviewed=True,
                           horizon_reviewed=True)["status"], "CONTROLS_DECLARED_NOT_VERIFIED")

    def test_blocked(self):
        for kwargs in ({"constant_acceleration_uncontrolled": True}, {"damping_reviewed": False}, {"horizon_reviewed": False}):
            self.assertEqual(F(**kwargs)["status"], "EXTRAPOLATION_DECLARATION_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(constant_acceleration_uncontrolled=False)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(horizon_reviewed=0)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
