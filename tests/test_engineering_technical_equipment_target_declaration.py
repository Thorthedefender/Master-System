"""CAP-410: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_target_declaration as F


class ContractTests(unittest.TestCase):
    def test_declared_classes(self):
        for label in ("PRIMARY_COMPONENT", "SECONDARY_COMPONENT", "EXTERNAL_FIXTURE", "GENERAL_TEST"):
            r = F(target_class=label, matching_test_scope=True)
            self.assertEqual(r["target_class"], label)
            self.assertEqual(r["status"], "TARGET_DECLARED_NOT_VERIFIED")

    def test_ambiguous(self):
        r = F(target_class="AMBIGUOUS", matching_test_scope=True)
        self.assertEqual(r["status"], "TARGET_UNRESOLVED")
        self.assertIs(r["target_assigned"], False)

    def test_blocked(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "TARGET_SCOPE_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(target_class="GENERAL_TEST")["status"], "UNKNOWN_NO_DATA")
        self.assertIs(F()["target_inferred"], False)

    def test_invalid(self):
        for args in ({"target_class": " "}, {"target_class": 1}, {"matching_test_scope": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
