"""CAP-419: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_evidence_bound_separation as F


class ContractTests(unittest.TestCase):
    def test_bound_not_target(self):
        r = F(declared_upper_bound=90, matching_units=True, matching_test_scope=True)
        self.assertEqual(r["status"], "BOUND_DECLARED_NOT_VERIFIED")
        self.assertIsNone(r["configured_target"])
        self.assertIs(r["target_inferred"], False)

    def test_independent_values(self):
        r = F(declared_upper_bound=10, configured_target=90, matching_units=True, matching_test_scope=True)
        self.assertEqual(r["declared_upper_bound"], 10)
        self.assertEqual(r["configured_target"], 90)
        self.assertIs(r["target_changed"], False)
        self.assertIs(r["bound_computed"], False)

    def test_blocked(self):
        for args in ({"matching_units": False}, {"matching_test_scope": False}):
            self.assertEqual(F(**args)["status"], "BOUND_SCOPE_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(configured_target=4, matching_units=True, matching_test_scope=True)["status"],
                         "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"declared_upper_bound": True}, {"configured_target": -1}, {"matching_units": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
