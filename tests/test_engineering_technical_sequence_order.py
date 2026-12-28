"""CAP-401: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_sequence_order as F


class ContractTests(unittest.TestCase):
    def test_order(self):
        r = F(step_ordinals=(1, 4, 9), matching_test_day=True)
        self.assertEqual(r["step_ordinals"], (1, 4, 9))
        self.assertEqual(r["status"], "ORDER_DECLARED_NOT_VERIFIED")

    def test_unresolved(self):
        for steps in ((2, 1), (2, 2)):
            r = F(step_ordinals=steps, matching_test_day=True)
            self.assertEqual(r["status"], "ORDER_UNRESOLVED")
            self.assertEqual(r["step_ordinals"], steps)
            self.assertIs(r["order_rewritten"], False)

    def test_blocked(self):
        self.assertEqual(F(matching_test_day=False)["status"], "TEST_DAY_BLOCKED")

    def test_missing(self):
        for args in ({}, {"step_ordinals": (), "matching_test_day": True}):
            self.assertEqual(F(**args)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"step_ordinals": (True,)}, {"step_ordinals": (-1,)}, {"matching_test_day": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
