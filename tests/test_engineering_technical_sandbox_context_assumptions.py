"""CAP-431: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_sandbox_context_assumptions as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(isolated=True, no_live_dependencies=True, stoppable=True, context_changed=False)
        self.assertEqual(r["status"], "CONTEXT_DECLARED_NOT_VERIFIED")
        self.assertIs(r["actual_safety_verified"], False)

    def test_blocked(self):
        for args in ({"isolated": False}, {"no_live_dependencies": False}, {"stoppable": False}):
            self.assertEqual(F(**args)["status"], "SANDBOX_CONTEXT_BLOCKED")

    def test_unknown(self):
        r = F()
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["declarations"]["isolated"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"isolated": 1}, {"no_live_dependencies": "yes"}, {"stoppable": 0}, {"context_changed": []}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(isolated=True, no_live_dependencies=True, stoppable=True, context_changed=True)
        self.assertEqual(r["status"], "FRESH_CONTEXT_REVIEW_REQUIRED")
        self.assertIs(r["assumptions_promoted"], False)

    def test_no_authority(self):
        r = F()
        for k in ("actual_safety_verified", "assumptions_promoted", "test_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
