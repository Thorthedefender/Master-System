"""CAP-381: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_historical_test_levels as F


class ContractTests(unittest.TestCase):
    def test_distinct(self):
        r = F(historical_level=5, current_level=1, historical_record_valid=True,
              current_retest_valid=True)
        self.assertEqual((r["historical_level"], r["current_level"]), (5, 1))

    def test_no_current_from_history(self):
        r = F(historical_level=5, historical_record_valid=True)
        self.assertEqual(r["current_status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(r["current_level"])

    def test_blocked(self):
        r = F(historical_level=5, historical_record_valid=False)
        self.assertEqual(r["historical_status"], "DECLARED_RECORD_BLOCKED")

    def test_invalid(self):
        for args in ({"historical_level": True}, {"current_level": -1},
                     {"current_retest_valid": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_extrapolation(self):
        self.assertIs(F()["level_extrapolated"], False)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
