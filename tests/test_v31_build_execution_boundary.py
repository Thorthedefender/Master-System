"""CAP-331: unsupported declared V3.1 build cannot use legacy execution."""
import unittest
from services.relational.msc_relational_simulator import (
    V31_BUILD_ERROR, require_no_v31_build, describe_v31_build_boundary, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver

SOURCE = "Learning_Thor_Simulator_V3.1_COMPLETE_2026-09-30.md"


class V31BuildBoundaryTests(unittest.TestCase):
    def test_labels(self):
        for label in ("V3.1-COMPLETE", "Archive/" + SOURCE + "#build"):
            with self.assertRaisesRegex(ValueError, V31_BUILD_ERROR):
                require_no_v31_build(label)

    def test_nested_dependency(self):
        with self.assertRaisesRegex(ValueError, V31_BUILD_ERROR):
            require_no_v31_build(provenance={"dependencies": [{"metadata": {"build_id": "V3.1-COMPLETE"}}]})

    def test_resolver(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"simulator_build": "V3.1-COMPLETE"}}, {})
        self.assertIn(V31_BUILD_ERROR, incompatible)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, V31_BUILD_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                simulator_build="V3.1-COMPLETE", simulation_count=0)

    def test_metadata_and_generic_cycle(self):
        row = {"build_id": "MSC-V2.2"}
        row["metadata"] = row
        require_no_v31_build(provenance=row)
        result = describe_v31_build_boundary()
        self.assertTrue(result["source_declared_not_yet_run"])
        self.assertFalse(result["runnable"])
        self.assertFalse(result["native_build_implemented"])


if __name__ == "__main__":
    unittest.main()
