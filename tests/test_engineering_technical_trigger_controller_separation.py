"""CAP-423: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_trigger_controller_separation as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(trigger_component="SCHEDULER", controller_component="TEST_HARNESS", scope_matches=True)
        self.assertEqual(r["status"], "ROLES_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["trigger_component"], "SCHEDULER")
        self.assertEqual(r["controller_component"], "TEST_HARNESS")

    def test_blocked(self):
        self.assertEqual(F(scope_matches=False)["status"], "ROLE_SCOPE_BLOCKED")

    def test_unknown(self):
        r = F(trigger_component="FIXTURE", scope_matches=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(r["controller_component"])
        self.assertIs(r["controller_inferred"], False)

    def test_invalid(self):
        for args in ({"trigger_component": "OTHER"}, {"controller_component": True}, {"scope_matches": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(trigger_component="FIXTURE", controller_component="FIXTURE", scope_matches=True)
        self.assertEqual(r["status"], "ROLES_DECLARED_NOT_VERIFIED")
        self.assertIs(r["trigger_inferred"], False)

    def test_no_authority(self):
        r = F()
        for k in ("telemetry_persisted", "trigger_inferred", "controller_inferred", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
