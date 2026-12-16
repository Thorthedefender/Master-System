"""CAP-417: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_scenario_label as F


class ContractTests(unittest.TestCase):
    def test_declared(self):
        for label in ("DEMONSTRATION_REPORTED", "WITHIN_DECLARED_RANGE", "OUTSIDE_EVIDENCE"):
            r = F(scenario_label=label, matching_test_scope=True)
            self.assertEqual(r["scenario_label"], label)
            self.assertEqual(r["status"], "SCENARIO_LABEL_NOT_VERIFIED")

    def test_unresolved(self):
        for label in ("UNCONFIRMED", "AUTHORIZATION_UNRESOLVED", "CONFIGURATION_UNRESOLVED"):
            self.assertEqual(F(scenario_label=label, matching_test_scope=True)["status"],
                             "SCENARIO_UNRESOLVED")

    def test_blocked(self):
        self.assertEqual(F(scenario_label="GATE_BLOCKED")["status"], "SCENARIO_BLOCKED")
        self.assertEqual(F(matching_test_scope=False)["status"], "SCENARIO_BLOCKED")

    def test_unknown(self):
        r = F()
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(r["probability"])
        self.assertIs(r["classification_computed"], False)
        self.assertIs(r["safety_clearance_granted"], False)

    def test_invalid(self):
        for args in ({"scenario_label": "PASS"}, {"matching_test_scope": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
