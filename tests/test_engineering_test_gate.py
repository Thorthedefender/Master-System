"""CAP-370: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_test_gate as F


class ContractTests(unittest.TestCase):
    def test_censored(self):
        self.assertEqual(F(gate_active=True, gate_prevented_test=True)["status"],
                         "DECLARED_GATE_CENSORED")

    def test_no_gate(self):
        self.assertEqual(F(gate_active=False, gate_prevented_test=False)["status"],
                         "NO_GATE_DECLARED_NOT_VALIDATED")

    def test_unknown_and_conflict(self):
        self.assertEqual(F(gate_active=True)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(gate_active=False, gate_prevented_test=True)["status"],
                         "CONTRADICTORY_DECLARATIONS")
        self.assertEqual(F(gate_active=True, gate_prevented_test=True, occurrence_observed=True)["status"],
                         "CONTRADICTORY_DECLARATIONS")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(gate_active=1)

    def test_no_authority(self):
        r = F()
        self.assertIsNone(r["threshold_bound"])
        for k in ("capacity_inferred", "calibration_performed", "permission_granted",
                  "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
