"""CAP-460: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_site_constraints as F


class ContractTests(unittest.TestCase):
    def test_independent(self):
        r = F(equipment_at_test_site=True, long_term_installation_feasible=False)
        self.assertEqual(r["status"], "SITE_CONSTRAINTS_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["declarations"]["long_term_installation_feasible"], "DECLARED_ABSENT")

    def test_reverse(self):
        r = F(equipment_at_test_site=False, long_term_installation_feasible=True)
        self.assertEqual(r["declarations"]["equipment_at_test_site"], "DECLARED_ABSENT")

    def test_missing(self):
        r = F(equipment_at_test_site=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["declarations"]["long_term_installation_feasible"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(equipment_at_test_site=1)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
