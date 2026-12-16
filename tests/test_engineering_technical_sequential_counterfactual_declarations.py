"""CAP-438: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_sequential_counterfactual_declarations as F


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.valid = {"explicit_chain_request": True, "conditional_chain_label": True, "assumptions_documented": True, "sandbox_isolated": True, "gates_respected": True, "no_history_promotion": True}

    def test_positive(self):
        self.assertEqual(F(**self.valid)["status"], "CONDITIONAL_CHAIN_DECLARED_NOT_VERIFIED")

    def test_each_blocker(self):
        for field in self.valid:
            with self.subTest(field=field):
                self.assertEqual(F(**{**self.valid, field: False})["status"], "CONDITIONAL_CHAIN_BLOCKED")

    def test_each_missing(self):
        for field in self.valid:
            with self.subTest(field=field):
                self.assertEqual(F(**{**self.valid, field: None})["status"], "UNKNOWN_NO_DATA")

    def test_failure_precedes_unknown(self):
        self.assertEqual(F(explicit_chain_request=False)["status"], "CONDITIONAL_CHAIN_BLOCKED")

    def test_invalid(self):
        for field in self.valid:
            with self.assertRaises(ValueError):
                F(**{field: 1})

    def test_no_authority(self):
        for k in ("test_executed", "simulation_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(F(**self.valid)[k], False)
