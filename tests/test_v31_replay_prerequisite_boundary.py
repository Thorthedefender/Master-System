"""CAP-335: caller-declared replay completion cannot authorize execution."""
import unittest
from services.relational.msc_relational_simulator import (
    V31_REPLAY_PREREQUISITE_ERROR, require_no_unverified_v31_replay,
    describe_v31_replay_prerequisite_boundary, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver


class V31ReplayPrerequisiteBoundaryTests(unittest.TestCase):
    def test_claims_never_authorize(self):
        for claim in (True, False, None, {"verified": True}):
            with self.assertRaisesRegex(ValueError, V31_REPLAY_PREREQUISITE_ERROR):
                require_no_unverified_v31_replay(provenance={"v31_replay_verified": claim})

    def test_nested_receipt(self):
        with self.assertRaisesRegex(ValueError, V31_REPLAY_PREREQUISITE_ERROR):
            require_no_unverified_v31_replay(provenance={"dependencies": [{"metadata": {"v31_replay_receipt": {}}}]})

    def test_resolver(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"v31_replay_complete": True}}, {})
        self.assertIn(V31_REPLAY_PREREQUISITE_ERROR, incompatible)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, V31_REPLAY_PREREQUISITE_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                directionality_evidence={"v31_replay_prerequisites": {"complete": True}},
                simulation_count=0)

    def test_requirements_not_proof(self):
        result = describe_v31_replay_prerequisite_boundary()
        for key in ("historical_replay_required", "live_replay_required",
                    "calibration_required", "transfer_weighting_required",
                    "held_out_validation_required"):
            self.assertTrue(result[key])
        for key in ("native_prerequisites_verified", "self_declared_receipt_authoritative",
                    "runnable", "source_evidence"):
            self.assertFalse(result[key])

    def test_generic_cycle(self):
        row = {"replay_complete": True}
        row["metadata"] = row
        require_no_unverified_v31_replay(provenance=row)


if __name__ == "__main__":
    unittest.main()
