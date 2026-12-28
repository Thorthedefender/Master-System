"""CAP-422: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_counterfactual_chain_label as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(sequential=True, chain_label="COUNTERFACTUAL CHAIN", observed_history=False)
        self.assertEqual(r["status"], "TEST_LABEL_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["chain_label"], "COUNTERFACTUAL CHAIN")

    def test_blocked(self):
        for args in ({"observed_history": True}, {"sequential": True, "chain_label": "INDEPENDENT"}, {"sequential": False, "chain_label": "COUNTERFACTUAL CHAIN"}):
            self.assertEqual(F(**args)["status"], "TEST_LABEL_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(sequential=True, observed_history=False)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(sequential=True, chain_label="COUNTERFACTUAL CHAIN")["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"chain_label": "HISTORY"}, {"sequential": 1}, {"observed_history": "no"}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(sequential=False, chain_label="INDEPENDENT", observed_history=False)
        self.assertEqual(r["status"], "TEST_LABEL_DECLARED_NOT_VERIFIED")
        self.assertIs(r["chain_generated"], False)

    def test_no_authority(self):
        r = F()
        for k in ("test_simulated", "history_recorded", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
