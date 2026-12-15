"""CAP-402: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_intraday_test_diagnostics as F


class ContractTests(unittest.TestCase):
    def test_declared(self):
        r = F(restart_count=0, test_trigger_count=3, operating_seconds=42, matching_test_scope=True)
        self.assertEqual(r["status"], "DIAGNOSTICS_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["counters"]["restart_count"], 0)

    def test_separation(self):
        r = F(restart_count=2)
        self.assertIsNone(r["counters"]["operating_seconds"])
        self.assertIs(r["daily_configuration_changed"], False)
        self.assertIs(r["diagnostics_computed"], False)

    def test_blocked(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "DIAGNOSTIC_SCOPE_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(matching_test_scope=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"restart_count": True}, {"operating_seconds": -1}, {"test_trigger_count": 2.5}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
