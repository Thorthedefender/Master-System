"""CAP-339: declared readiness is not verified replay or run completion."""
import unittest
from services.relational.msc_relational_simulator import (
    V31_READINESS_ERROR, require_no_unverified_v31_readiness,
    describe_v31_readiness_boundary, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver


class V31ReadinessBoundaryTests(unittest.TestCase):
    def test_source_status_not_execution(self):
        result = describe_v31_readiness_boundary()
        self.assertEqual(result["source_declared_status"], "READY / NOT YET RUN")
        self.assertTrue(result["source_declared_ready_for_replay"])
        self.assertIsNone(result["native_completed_draws"])
        for key in ("native_replay_verified", "native_execution_verified",
                    "native_release_verified", "runnable", "source_evidence"):
            self.assertFalse(result[key])

    def test_claims_never_authorize(self):
        for claim in (True, False, None, "READY", "COMPLETE"):
            with self.assertRaisesRegex(ValueError, V31_READINESS_ERROR):
                require_no_unverified_v31_readiness(provenance={"v31_ready": claim})

    def test_source_status_variants(self):
        for label in ("READY / NOT YET RUN",
                      "READY / DUAL-TIMELINE INTEGRATED / NOT YET RUN",
                      "READY_FOR_REPLAY_THEN_RUN"):
            with self.assertRaisesRegex(ValueError, V31_READINESS_ERROR):
                require_no_unverified_v31_readiness(provenance={"metadata": {"build_status": label}})

    def test_resolver(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"v31_run_status": "READY"}}, {})
        self.assertIn(V31_READINESS_ERROR, incompatible)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, V31_READINESS_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                directionality_evidence={"v31_readiness_receipt": {"ready": True}},
                simulation_count=0)

    def test_generic_cycle(self):
        row = {"status": "READY"}
        row["metadata"] = row
        require_no_unverified_v31_readiness(provenance=row)


if __name__ == "__main__":
    unittest.main()
