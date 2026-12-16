"""CAP-367: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_pre_event_provenance


class ContractTests(unittest.TestCase):
    def test_strictly_earlier(self):
        r = describe_engineering_pre_event_provenance(snapshot_tick=3, event_tick=4,
            causal_independence=True, matching_clock_basis=True)
        self.assertEqual(r["status"], "DECLARED_PRE_EVENT_CHRONOLOGY_NOT_VERIFIED")

    def test_equal_and_later_rejected(self):
        for tick in (4, 5):
            r = describe_engineering_pre_event_provenance(snapshot_tick=tick, event_tick=4,
                causal_independence=True, matching_clock_basis=True)
            self.assertEqual(r["status"], "NOT_STRICTLY_PRE_EVENT")

    def test_blocked_or_missing(self):
        self.assertEqual(describe_engineering_pre_event_provenance(causal_independence=False)["status"],
                         "DECLARED_PROVENANCE_BLOCKED")
        self.assertEqual(describe_engineering_pre_event_provenance(snapshot_tick=1, event_tick=2)["status"],
                         "UNKNOWN_NO_DATA")

    def test_invalid_ticks(self):
        for value in (True, -1, 1.5, "1"):
            with self.assertRaises(ValueError):
                describe_engineering_pre_event_provenance(snapshot_tick=value)

    def test_no_authority(self):
        r = describe_engineering_pre_event_provenance()
        for k in ("anchor_created", "calibration_performed", "permission_granted",
                  "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
