"""CAP-333: private section-index declarations are not replay authority."""
import unittest
from services.relational.msc_relational_simulator import (
    V31_EVENT_REGISTRY_ERROR, require_no_v31_event_registry,
    describe_v31_event_registry_boundary, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver

SOURCE = "Learning_Thor_Naughty_Test_Timeline_Event_Registry_v1.0.csv"
SOURCE_ID = "file_00000000f3d881f5aa645355f34292c9"


class V31EventRegistryBoundaryTests(unittest.TestCase):
    def test_labels(self):
        for label in (SOURCE, "Archive/" + SOURCE + "#index", SOURCE_ID):
            with self.assertRaisesRegex(ValueError, V31_EVENT_REGISTRY_ERROR):
                require_no_v31_event_registry(label)

    def test_nested_dependency(self):
        with self.assertRaisesRegex(ValueError, V31_EVENT_REGISTRY_ERROR):
            require_no_v31_event_registry(provenance={"dependencies": [{"source_manifest": {"sources": [{"file_id": SOURCE_ID}]}}]})

    def test_resolver(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"event_registry": {"source_ref": SOURCE}}}, {})
        self.assertIn(V31_EVENT_REGISTRY_ERROR, incompatible)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, V31_EVENT_REGISTRY_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                directionality_evidence={"event_registry_ref": SOURCE}, simulation_count=0)

    def test_metadata_not_events(self):
        result = describe_v31_event_registry_boundary()
        self.assertTrue(result["source_row_verification_required"])
        self.assertTrue(result["historical_live_isolation_required"])
        for key in ("section_marker_is_verified_event", "mention_is_evidence_of_occurrence",
                    "metadata_is_event_packet", "native_registry_imported",
                    "native_replay_verified", "runnable", "source_evidence"):
            self.assertFalse(result[key])

    def test_generic_and_cycles(self):
        row = {"registry_ref": "native-generic.csv"}
        row["metadata"] = row
        require_no_v31_event_registry(provenance=row)


if __name__ == "__main__":
    unittest.main()
