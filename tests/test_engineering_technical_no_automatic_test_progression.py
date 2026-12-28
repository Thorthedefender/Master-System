"""CAP-433: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_no_automatic_test_progression as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(sequential_requested=False, prior_step_output_used=False, scope_matches=True)
        self.assertEqual(r["status"], "INDEPENDENT_TEST_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["default_mode"], "INDEPENDENT")

    def test_blocked(self):
        for args in ({"sequential_requested": False, "prior_step_output_used": True}, {"scope_matches": False}):
            self.assertEqual(F(**args)["status"], "TEST_PROGRESSION_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(prior_step_output_used=True, scope_matches=True)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(sequential_requested=False, scope_matches=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"sequential_requested": 1}, {"prior_step_output_used": "yes"}, {"scope_matches": 0}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(sequential_requested=True, prior_step_output_used=True, scope_matches=True)
        self.assertEqual(r["status"], "SEQUENTIAL_TEST_DECLARED_NOT_VERIFIED")
        self.assertIs(r["next_step_scheduled"], False)

    def test_no_authority(self):
        r = F()
        for k in ("next_step_inferred", "next_step_scheduled", "test_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
