"""CAP-397: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_daily_measurement_summary as F


class ContractTests(unittest.TestCase):
    def test_distinct(self):
        r = F(declared_maximum=8, configured_limit=5, day_match=True, observed_record=True)
        self.assertEqual((r["declared_maximum"], r["configured_limit"]), (8, 5))
        self.assertEqual(r["status"], "MEASUREMENT_MAXIMUM_DECLARED_NOT_VERIFIED")

    def test_blocked(self):
        for args in ({"day_match": False}, {"observed_record": False}):
            self.assertEqual(F(**args)["status"], "MEASUREMENT_SUMMARY_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(declared_maximum=8)["status"], "UNKNOWN_NO_DATA")

    def test_no_computation(self):
        r = F()
        self.assertIs(r["maximum_computed"], False)
        self.assertIs(r["configured_limit_changed"], False)

    def test_invalid(self):
        for args in ({"declared_maximum": True}, {"configured_limit": -1}, {"day_match": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
