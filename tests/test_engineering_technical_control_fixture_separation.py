"""CAP-425: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_control_fixture_separation as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(fixture_category="MOCK", target_system_test=False, scope_matches=True)
        self.assertEqual(r["status"], "CONTROL_FIXTURE_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["fixture_category"], "MOCK")

    def test_blocked(self):
        for args in ({"scope_matches": False}, {"fixture_category": "REFERENCE", "target_system_test": True}):
            self.assertEqual(F(**args)["status"], "CONTROL_SCOPE_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(fixture_category="MOCK", scope_matches=True)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(target_system_test=False, scope_matches=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"fixture_category": "OTHER"}, {"target_system_test": 1}, {"scope_matches": 0}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(fixture_category="NEGATIVE_CONTROL")
        self.assertEqual(r["declarations"]["target_system_test"], "UNKNOWN_NO_DATA")
        self.assertIs(r["target_behavior_inferred"], False)

    def test_no_authority(self):
        r = F()
        for k in ("test_executed", "calibration_computed", "target_behavior_inferred", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
