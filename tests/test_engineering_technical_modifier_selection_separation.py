"""CAP-427: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_modifier_selection_separation as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(modifier_improved=True, mode_selected=False, scope_matches=True)
        self.assertEqual(r["status"], "INDEPENDENT_DECLARATIONS_NOT_VERIFIED")
        self.assertEqual(r["declarations"]["mode_selected"], "DECLARED_ABSENT")

    def test_blocked(self):
        self.assertEqual(F(modifier_improved=True, scope_matches=False)["status"], "SELECTION_SCOPE_BLOCKED")

    def test_unknown(self):
        r = F(modifier_improved=True, scope_matches=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["declarations"]["mode_selected"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"modifier_improved": 1}, {"mode_selected": "yes"}, {"scope_matches": 0}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(modifier_improved=False, mode_selected=True, scope_matches=True)
        self.assertEqual(r["declarations"]["mode_selected"], "DECLARED_PRESENT")
        self.assertIs(r["selection_installed"], False)

    def test_no_authority(self):
        r = F()
        for k in ("selection_inferred", "selection_installed", "mode_changed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
