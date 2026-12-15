"""CAP-453: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_instrument_range_guard as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        for value in (2, 3, 4):
            self.assertEqual(F(reading=value, lower_limit=2, upper_limit=4)["status"],
                             "READING_WITHIN_DECLARED_LIMITS_NOT_VERIFIED")

    def test_blocked(self):
        r = F(reading=5, lower_limit=2, upper_limit=4)
        self.assertEqual(r["status"], "READING_OUTSIDE_DECLARED_LIMITS")
        self.assertEqual(r["reading"], 5)
        self.assertFalse(r["reading_clipped"])

    def test_missing(self):
        self.assertEqual(F(reading=2, lower_limit=1)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for kwargs in ({"reading": True}, {"reading": float("nan")}, {"lower_limit": 4, "upper_limit": 2}):
            with self.assertRaises(ValueError):
                F(**kwargs)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
