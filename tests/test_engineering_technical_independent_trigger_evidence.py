"""CAP-424: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_independent_trigger_evidence as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(independent_trigger_record=True, harness_response_only=False, scope_matches=True)
        self.assertEqual(r["status"], "TRIGGER_RECORD_DECLARED_NOT_VERIFIED")
        self.assertIs(r["record_verified"], False)

    def test_blocked(self):
        for args in ({"harness_response_only": True, "independent_trigger_record": True}, {"scope_matches": False}, {"independent_trigger_record": False}):
            self.assertEqual(F(**args)["status"], "INDEPENDENT_TRIGGER_UNSUPPORTED")

    def test_unknown(self):
        self.assertEqual(F(independent_trigger_record=True, scope_matches=True)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(harness_response_only=False, scope_matches=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"independent_trigger_record": 1}, {"harness_response_only": "yes"}, {"scope_matches": 0}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(harness_response_only=True)
        self.assertEqual(r["declarations"]["independent_trigger_record"], "UNKNOWN_NO_DATA")
        self.assertIs(r["trigger_inferred"], False)

    def test_no_authority(self):
        r = F()
        for k in ("test_executed", "trigger_inferred", "record_verified", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
