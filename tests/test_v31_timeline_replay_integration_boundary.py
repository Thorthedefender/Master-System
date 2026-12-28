"""CAP-332: declared timeline integration is not legacy replay authority."""
import unittest
from services.relational.msc_relational_simulator import (
    V31_REPLAY_INTEGRATION_ERROR, require_no_v31_replay_integration,
    describe_v31_timeline_replay_boundary, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver

SOURCE = "Learning_Thor_Naughty_Test_Timeline_Replay_Integration_v3.1.md"


class V31ReplayIntegrationBoundaryTests(unittest.TestCase):
    def test_labels(self):
        for label in ("LT-NT-TIMELINE-REPLAY-1.0", "Archive/" + SOURCE + "#replay"):
            with self.assertRaisesRegex(ValueError, V31_REPLAY_INTEGRATION_ERROR):
                require_no_v31_replay_integration(label)

    def test_nested_dependency(self):
        with self.assertRaisesRegex(ValueError, V31_REPLAY_INTEGRATION_ERROR):
            require_no_v31_replay_integration(provenance={"dependencies": [{"metadata": {"replay_id": "LT-NT-TIMELINE-REPLAY-1.0"}}]})

    def test_resolver(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"timeline_replay": {"integration_id": "LT-NT-TIMELINE-REPLAY-1.0"}}}, {})
        self.assertIn(V31_REPLAY_INTEGRATION_ERROR, incompatible)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, V31_REPLAY_INTEGRATION_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                directionality_evidence={"replay_ref": SOURCE}, simulation_count=0)

    def test_metadata_and_generic_cycle(self):
        row = {"replay_id": "native-generic"}
        row["metadata"] = row
        require_no_v31_replay_integration(provenance=row)
        result = describe_v31_timeline_replay_boundary()
        for key in ("chronological_order_required", "historical_live_isolation_required", "source_gap_censoring_required"):
            self.assertTrue(result[key])
        for key in ("gap_is_evidence_of_nonoccurrence", "native_replay_implemented", "runnable", "source_evidence"):
            self.assertFalse(result[key])


if __name__ == "__main__":
    unittest.main()
