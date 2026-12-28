"""CAP-338: a run-count claim is not native execution authority."""
import unittest
from services.relational.msc_relational_simulator import (
    V31_RUN_COUNT_ERROR, require_no_unverified_v31_run_count, V31_REQUIRED_RUN_COUNT, SIMULATION_COUNT_REQUIRED,
    describe_v31_run_count_boundary, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver


class V31RunCountBoundaryTests(unittest.TestCase):
    def test_exact_requirement_not_execution(self):
        result = describe_v31_run_count_boundary()
        self.assertEqual(result["source_declared_required_draws"], 1_000_000)
        self.assertEqual(V31_REQUIRED_RUN_COUNT, 1_000_000)
        self.assertIsNone(result["native_completed_draws"])
        self.assertTrue(result["exact_count_required"])
        for key in ("count_alone_authorizes_execution", "native_execution_verified",
                    "runnable", "source_evidence"):
            self.assertFalse(result[key])

    def test_counts_are_not_receipts(self):
        for count in (0, 999_999, 1_000_000, 1_000_001, True, None):
            with self.assertRaisesRegex(ValueError, V31_RUN_COUNT_ERROR):
                require_no_unverified_v31_run_count(provenance={"v31_simulation_count": count})

    def test_nested_receipt(self):
        with self.assertRaisesRegex(ValueError, V31_RUN_COUNT_ERROR):
            require_no_unverified_v31_run_count(provenance={"dependencies": [{"execution": {
                "v31_run_count_receipt": {"completed": 1_000_000}}}]})

    def test_resolver(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"v31_completed_run_count": 1_000_000}}, {})
        self.assertIn(V31_RUN_COUNT_ERROR, incompatible)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, V31_RUN_COUNT_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                directionality_evidence={"v31_required_simulation_count": 1_000_000},
                simulation_count=0)

    def test_legacy_requirement_unchanged(self):
        self.assertEqual(SIMULATION_COUNT_REQUIRED, 1_000_000)
        row = {"simulation_count": 10}
        row["metadata"] = row
        require_no_unverified_v31_run_count(provenance=row)


if __name__ == "__main__":
    unittest.main()
