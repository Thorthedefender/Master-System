"""CAP-395: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_baseline_precedence as F


class ContractTests(unittest.TestCase):
    def test_precedence(self):
        r = F(approved_baseline_id="v2", provisional_id="draft", approved_is_later=True,
              provisional_requested=False)
        self.assertEqual(r["status"], "APPROVED_PRECEDENCE_DECLARED_NOT_VERIFIED")
        self.assertIs(r["baseline_installed"], False)

    def test_substitution(self):
        self.assertEqual(F(approved_baseline_id="v2", approved_is_later=True,
                           provisional_requested=True)["status"], "PROVISIONAL_SUBSTITUTION_BLOCKED")

    def test_same_identifier(self):
        self.assertEqual(F(approved_baseline_id="v", provisional_id="v")["status"],
                         "CONFLICTING_BASELINE_IDENTIFIERS")

    def test_unknown_order(self):
        self.assertEqual(F(approved_baseline_id="v2", provisional_requested=True)["status"],
                         "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"approved_baseline_id": " "}, {"approved_is_later": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
