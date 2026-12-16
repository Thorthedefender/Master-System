"""CAP-324: explicit superseded simulator build cannot be executed by V2.2."""
import unittest

from services.relational.msc_relational_simulator import (
    LEGACY_V3_BUILD_ERROR, require_no_legacy_v3_build, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver


class LegacyV3BuildTests(unittest.TestCase):
    def test_build_and_source(self):
        for label in ("V3.0-COMPLETE", "Protocols/Learning_Thor_Simulator_V3.0_COMPLETE_2026-09-29.md"):
            with self.assertRaisesRegex(ValueError, LEGACY_V3_BUILD_ERROR):
                require_no_legacy_v3_build(label)

    def test_nested_dependency(self):
        with self.assertRaisesRegex(ValueError, LEGACY_V3_BUILD_ERROR):
            require_no_legacy_v3_build(provenance={"dependencies": {"simulator_build": "V3.0-COMPLETE"}})

    def test_unrelated_build_and_cycle(self):
        row = {"build": "MSC-V2.2"}
        row["metadata"] = row
        require_no_legacy_v3_build("V3.1-COMPLETE", provenance=row)

    def test_dependency_incompatible(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"simulator_build": "V3.0-COMPLETE"}}, {})
        self.assertIn(LEGACY_V3_BUILD_ERROR, incompatible)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, LEGACY_V3_BUILD_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                simulator_build="V3.0-COMPLETE", simulation_count=0)


if __name__ == "__main__":
    unittest.main()
