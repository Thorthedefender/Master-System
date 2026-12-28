"""CAP-330: declared V3.1 replay protocol cannot execute through legacy core."""
import unittest

from services.relational.msc_relational_simulator import (
    V31_PROTOCOL_ERROR, require_no_v31_protocol, describe_v31_replay_requirements,
    run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver

SOURCE = "Learning_Thor_Naughty_Test_Protocol_v3.1_COMPLETE.md"


class V31ProtocolBoundaryTests(unittest.TestCase):
    def test_declared_protocol_and_path(self):
        for label in ("LT-NT-3.1", SOURCE, "Protocols/" + SOURCE + "#status"):
            with self.assertRaisesRegex(ValueError, V31_PROTOCOL_ERROR):
                require_no_v31_protocol(label)

    def test_nested_frozen_dependency(self):
        with self.assertRaisesRegex(ValueError, V31_PROTOCOL_ERROR):
            require_no_v31_protocol(provenance={"dependencies": {"metadata": {"protocol_id": "LT-NT-3.1"}}})

    def test_resolver_incompatible(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"protocol_id": "LT-NT-3.1"}}, {})
        self.assertIn(V31_PROTOCOL_ERROR, incompatible)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, V31_PROTOCOL_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                protocol_id="LT-NT-3.1", simulation_count=0)

    def test_requirements_not_readiness(self):
        result = describe_v31_replay_requirements()
        for key in ("historical_replay_required", "live_replay_required",
                    "separate_source_labels_required", "source_gaps_censored",
                    "held_out_validation_required", "replay_before_sampling_required"):
            self.assertTrue(result[key])
        for key in ("native_protocol_implemented", "native_replay_verified",
                    "runnable", "source_evidence"):
            self.assertFalse(result[key])

    def test_generic_and_cycles(self):
        row = {"protocol_id": "MSC-V2.2"}
        row["metadata"] = row
        require_no_v31_protocol(provenance=row)


if __name__ == "__main__":
    unittest.main()
