"""CAP-385: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_precision_guard as F


class ContractTests(unittest.TestCase):
    def test_range(self):
        r = F(ordinal_range=(2, 5))
        self.assertEqual(r["ordinal_range"], (2, 5))
        self.assertEqual(r["status"], "ORDINAL_RANGE_ONLY_NOT_CALIBRATED")

    def test_no_false_precision(self):
        r = F(ordinal_range=(3, 3), compatible_measurement=True)
        self.assertIsNone(r["numeric_center"])
        self.assertIsNone(r["threshold_vector"])

    def test_blocked(self):
        self.assertEqual(F(ordinal_range=(2, 5), compatible_measurement=False)["status"],
                         "MEASUREMENT_COMPATIBILITY_BLOCKED")

    def test_missing(self):
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"ordinal_range": (5, 2)}, {"ordinal_range": (True, 2)},
                     {"ordinal_range": [1, 2]}, {"compatible_measurement": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
