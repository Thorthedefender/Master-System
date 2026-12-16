"""CAP-437: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_pure_counterfactual_declarations as F


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.valid = {"hypothetical_declared": True, "baseline_frozen": True, "sandbox_isolated": True, "model_only_label": True, "no_observation_claim": True, "no_evidence_promotion": True}

    def test_positive(self):
        self.assertEqual(F(**self.valid)["status"], "COUNTERFACTUAL_FIXTURE_DECLARED_NOT_VERIFIED")

    def test_each_blocker(self):
        for field in self.valid:
            with self.subTest(field=field):
                self.assertEqual(F(**{**self.valid, field: False})["status"], "COUNTERFACTUAL_FIXTURE_BLOCKED")

    def test_each_missing(self):
        for field in self.valid:
            with self.subTest(field=field):
                self.assertEqual(F(**{**self.valid, field: None})["status"], "UNKNOWN_NO_DATA")

    def test_failure_precedes_unknown(self):
        self.assertEqual(F(hypothetical_declared=False)["status"], "COUNTERFACTUAL_FIXTURE_BLOCKED")

    def test_invalid(self):
        for field in self.valid:
            with self.assertRaises(ValueError):
                F(**{field: 1})

    def test_no_authority(self):
        for k in ("test_executed", "simulation_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(F(**self.valid)[k], False)
