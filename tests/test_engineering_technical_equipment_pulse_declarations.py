"""CAP-408: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_pulse_declarations as F


class ContractTests(unittest.TestCase):
    def test_preserves_order(self):
        phases = ("BASELINE", "PULSE", "EXTERNAL_INPUT", "PULSE", "HOLD", "DECAY")
        r = F(phases=phases, external_pulse_reported=True,
              independent_operation_reported=False, matching_test_scope=True)
        self.assertEqual(r["status"], "PULSE_DECLARATIONS_NOT_VERIFIED")
        self.assertEqual(r["phases"], phases)

    def test_separation(self):
        r = F(external_pulse_reported=True)
        self.assertEqual(r["declarations"]["independent_operation_reported"], "UNKNOWN_NO_DATA")
        self.assertIs(r["causality_inferred"], False)
        self.assertIs(r["classifier_applied"], False)

    def test_blocked(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "PULSE_SCOPE_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(phases=(), matching_test_scope=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"phases": ("INVALID",)}, {"phases": ["PULSE"]}, {"external_pulse_reported": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
