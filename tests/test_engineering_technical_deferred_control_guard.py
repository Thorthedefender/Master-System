"""CAP-394: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_deferred_control_guard as F


class ContractTests(unittest.TestCase):
    def test_deferred_states(self):
        for state in ("DEFERRED", "PENDING", "QUEUED", "CANDIDATE", "NOT_FOR_TODAY"):
            r = F(declared_state=state)
            self.assertEqual(r["status"], "DEFERRED_NON_OPERATIVE")
            self.assertIs(r["control_activated"], False)

    def test_active_declarations(self):
        for state in ("INTEGRATED", "CANONICAL", "MODEL_FIXED", "ACTIVE"):
            r = F(declared_state=state)
            self.assertEqual(r["status"], "ACTIVE_STATE_DECLARED_NOT_INSTALLED")
            self.assertIs(r["control_installed"], False)

    def test_no_promotion(self):
        self.assertIs(F(declared_state="DEFERRED")["promotion_performed"], False)

    def test_unknown(self):
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for state in ("", "APPROVED", True):
            with self.assertRaises(ValueError):
                F(declared_state=state)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
