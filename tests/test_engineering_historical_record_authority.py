"""CAP-383: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_historical_record_authority as F


class ContractTests(unittest.TestCase):
    def test_history_not_authority(self):
        r = F(historical_observation=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertIs(r["historical_observation_grants_authority"], False)

    def test_denied(self):
        self.assertEqual(F(historical_observation=True, current_authorization=False,
                           matching_scope=True)["status"], "CURRENT_USE_BLOCKED")

    def test_scope(self):
        self.assertEqual(F(current_authorization=True, matching_scope=False)["status"],
                         "CURRENT_USE_BLOCKED")

    def test_explicit_not_grant(self):
        r = F(current_authorization=True, matching_scope=True)
        self.assertEqual(r["status"], "CURRENT_AUTHORIZATION_DECLARED_NOT_GRANTED")
        self.assertIs(r["current_use_authorized"], False)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(current_authorization=1)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
