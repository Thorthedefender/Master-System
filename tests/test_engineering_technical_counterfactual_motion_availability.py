"""CAP-426: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_counterfactual_motion_availability as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(hypothetical_only=True, chronological_replay=False)
        self.assertEqual(r["status"], "N/A — COUNTERFACTUAL")
        self.assertIsNone(r["velocity"])
        self.assertIsNone(r["acceleration"])

    def test_blocked(self):
        for args in ({"hypothetical_only": True, "chronological_replay": True}, {"chronological_replay": True, "ordered_samples_declared": False}):
            self.assertEqual(F(**args)["status"], "MOTION_PROVENANCE_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(hypothetical_only=True)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(hypothetical_only=False, chronological_replay=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"hypothetical_only": 1}, {"chronological_replay": "yes"}, {"ordered_samples_declared": 0}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(hypothetical_only=False, chronological_replay=True, ordered_samples_declared=True)
        self.assertEqual(r["status"], "REPLAY_DECLARED_NOT_VERIFIED")
        self.assertIsNone(r["velocity"])
        self.assertIsNone(r["acceleration"])

    def test_no_authority(self):
        r = F()
        for k in ("motion_computed", "replay_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
