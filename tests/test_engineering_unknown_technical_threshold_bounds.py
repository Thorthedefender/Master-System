"""CAP-384: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_unknown_threshold_bounds as F


class ContractTests(unittest.TestCase):
    def test_interval(self):
        r = F(lower_bound=2, upper_bound=8, compatible_bounds=True)
        self.assertEqual(r["declared_interval"], (2, 8))
        self.assertIsNone(r["threshold"])
        self.assertIsNone(r["center"])

    def test_missing(self):
        r = F(lower_bound=2, compatible_bounds=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(r["declared_interval"])

    def test_blocked(self):
        for args in ({"lower_bound": 9, "upper_bound": 2, "compatible_bounds": True},
                     {"lower_bound": 2, "upper_bound": 8, "compatible_bounds": False}):
            r = F(**args)
            self.assertEqual(r["status"], "DECLARED_BOUNDS_BLOCKED")
            self.assertIsNone(r["declared_interval"])

    def test_invalid(self):
        for args in ({"lower_bound": True}, {"upper_bound": -1}, {"compatible_bounds": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_unknown_compatibility(self):
        self.assertEqual(F(lower_bound=2, upper_bound=8)["status"], "UNKNOWN_NO_DATA")

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
