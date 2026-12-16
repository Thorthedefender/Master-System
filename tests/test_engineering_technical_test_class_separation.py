"""CAP-420: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_test_class_separation as F


class ContractTests(unittest.TestCase):
    def test_class_does_not_set_severity(self):
        r = F(test_class="STRESS", scope_matches=True)
        self.assertEqual(r["status"], "TEST_CLASS_DECLARED_NOT_VERIFIED")
        self.assertIsNone(r["severity"])
        self.assertIs(r["severity_inferred"], False)

    def test_independent_inputs(self):
        r = F(test_class="UNIT", severity=9, execution_authorized=False, scope_matches=True)
        self.assertEqual(r["severity"], 9)
        self.assertEqual(r["declarations"]["execution_authorized"], "DECLARED_ABSENT")
        self.assertIs(r["progression_inferred"], False)

    def test_blocked(self):
        self.assertEqual(F(test_class="UNIT", scope_matches=False)["status"], "TEST_SCOPE_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(test_class="UNIT")["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(scope_matches=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"test_class": "OTHER"}, {"severity": True}, {"scope_matches": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("test_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
