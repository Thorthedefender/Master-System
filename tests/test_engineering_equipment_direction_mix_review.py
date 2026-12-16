"""CAP-470: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_direction_mix_review as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(direction_mix_declared=True, capacity_separate=True, shared_multiplier=False, input_supported=True)["status"], "DIRECTION_MIX_DECLARED_NOT_VERIFIED")

    def test_blocked(self):
        self.assertEqual(F(shared_multiplier=True)["status"], "DIRECTION_MIX_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(capacity_separate=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(shared_multiplier="yes")

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
