"""CAP-403: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_historical_test_context as F


class ContractTests(unittest.TestCase):
    def test_declared(self):
        r = F(historical_report_available=True, current_report_available=True,
              comparison_declared=True, matching_test_scope=True)
        self.assertEqual(r["status"], "COMPARISON_DECLARED_NOT_VERIFIED")

    def test_separation(self):
        r = F(historical_report_available=True)
        self.assertEqual(r["declarations"]["current_report_available"], "UNKNOWN_NO_DATA")
        self.assertIs(r["historical_promoted_to_current"], False)
        self.assertIs(r["comparison_computed"], False)

    def test_blocked(self):
        for args in ({"matching_test_scope": False}, {"historical_report_available": False},
                     {"current_report_available": False}):
            self.assertEqual(F(**args)["status"], "OVERLAY_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(matching_test_scope=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(comparison_declared=1)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
