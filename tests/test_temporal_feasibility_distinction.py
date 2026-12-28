"""CAP-361: TemporalFeasibility modifier."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_temporal_feasibility


class TemporalFeasibilityTests(unittest.TestCase):
    def test_horizon_constraint_distinct_from_topology(self):
        r = describe_temporal_feasibility(topology_possible=True, time_horizon_fits=False)
        self.assertEqual(r["timing_status"], "DECLARED_TIME_HORIZON_CONSTRAINT")
        self.assertEqual(r["declarations"]["topology_possible"], "DECLARED_PRESENT")
        self.assertEqual(r["declarations"]["available_now"], "UNKNOWN_NO_DATA")

    def test_fit_not_clearance(self):
        r = describe_temporal_feasibility(topology_possible=True, time_horizon_fits=True, available_now=False)
        self.assertEqual(r["timing_status"], "DECLARED_HORIZON_FIT_NOT_CLEARANCE")
        self.assertEqual(r["declarations"]["available_now"], "DECLARED_ABSENT")

    def test_topology_constraint(self):
        r = describe_temporal_feasibility(topology_possible=False, time_horizon_fits=True)
        self.assertEqual(r["timing_status"], "DECLARED_TOPOLOGY_CONSTRAINT")

    def test_unknown_and_invalid(self):
        self.assertEqual(describe_temporal_feasibility()["timing_status"], "UNKNOWN_NO_DATA")
        self.assertEqual(describe_temporal_feasibility(topology_possible=True)["timing_status"], "UNKNOWN_NO_DATA")
        with self.assertRaises(ValueError):
            describe_temporal_feasibility(time_horizon_fits="soon")

    def test_no_authority(self):
        r = describe_temporal_feasibility(topology_possible=True, time_horizon_fits=True, available_now=True)
        for k in ("route_verified", "availability_inferred", "forecast_computed", "permission_granted",
                  "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
