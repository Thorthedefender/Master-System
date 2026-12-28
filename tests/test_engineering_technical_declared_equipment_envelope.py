"""CAP-406: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_declared_equipment_envelope as F


class ContractTests(unittest.TestCase):
    def test_declared(self):
        for label in ("BELOW_RANGE", "WITHIN_RANGE", "NEW_OUTPUT_REPORTED", "EDGE_TEST", "OUTSIDE_EVIDENCE"):
            r = F(envelope_label=label, test_gate_open=True, matching_test_scope=True)
            self.assertEqual(r["status"], "ENVELOPE_LABEL_NOT_VERIFIED")
            self.assertEqual(r["envelope_label"], label)

    def test_blocked(self):
        for args in ({"test_gate_open": False}, {"matching_test_scope": False},
                     {"envelope_label": "GATE_LIMITED"}):
            self.assertEqual(F(**args)["status"], "ENVELOPE_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(envelope_label="EDGE_TEST", matching_test_scope=True)["status"], "UNKNOWN_NO_DATA")

    def test_no_clearance(self):
        r = F(envelope_label="WITHIN_RANGE", test_gate_open=True, matching_test_scope=True)
        for k in ("classification_inferred", "operating_limits_changed", "safety_clearance_granted"):
            self.assertIs(r[k], False)

    def test_invalid(self):
        for args in ({"envelope_label": " "}, {"test_gate_open": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
