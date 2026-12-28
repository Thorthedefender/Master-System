"""CAP-409: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_duration_separation as F


class ContractTests(unittest.TestCase):
    def test_separate(self):
        r = F(raw_run_seconds=60, externally_driven_seconds=50, matching_test_scope=True)
        self.assertEqual(r["status"], "DURATIONS_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["raw_run_seconds"], 60)
        self.assertEqual(r["externally_driven_seconds"], 50)
        self.assertIsNone(r["adjusted_duration"])

    def test_zero(self):
        r = F(raw_run_seconds=0, externally_driven_seconds=0, matching_test_scope=True)
        self.assertEqual(r["status"], "DURATIONS_DECLARED_NOT_VERIFIED")
        self.assertIs(r["adjustment_computed"], False)

    def test_inconsistent(self):
        r = F(raw_run_seconds=3, externally_driven_seconds=4, matching_test_scope=True)
        self.assertEqual(r["status"], "DURATION_INCONSISTENT")
        self.assertIsNone(r["adjusted_duration"])

    def test_blocked_or_unknown(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "DURATION_SCOPE_BLOCKED")
        self.assertEqual(F(raw_run_seconds=5, matching_test_scope=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"raw_run_seconds": -1}, {"externally_driven_seconds": True},
                     {"raw_run_seconds": 2.5}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
