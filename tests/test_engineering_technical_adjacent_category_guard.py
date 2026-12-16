"""CAP-386: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_adjacent_category_guard as F


class ContractTests(unittest.TestCase):
    def test_declared(self):
        r = F(reference_category="fixture-a", target_category="fixture-b",
              adjacent_in_schema=True, compatible_context=True, transfer_blocked=False)
        self.assertEqual(r["status"], "TECHNICAL_ADJACENCY_DECLARED_NOT_VERIFIED")
        self.assertIs(r["threshold_transferred"], False)

    def test_blocked(self):
        self.assertEqual(F(transfer_blocked=True)["status"], "DECLARED_ADJACENCY_BLOCKED")

    def test_same_category(self):
        self.assertEqual(F(reference_category="fixture", target_category="fixture")["status"],
                         "DECLARED_ADJACENCY_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(adjacent_in_schema=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"target_category": " "}, {"compatible_context": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
