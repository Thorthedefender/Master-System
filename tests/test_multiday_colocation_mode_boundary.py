"""CAP-340: explicitly disabled mode cannot be silently enabled."""
import unittest
from services.relational.msc_relational_simulator import (
    MULTIDAY_COLOCATION_MODE_ERROR, require_no_multiday_colocation_mode,
    describe_multiday_colocation_mode_boundary, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver


class MultidayColocationModeBoundaryTests(unittest.TestCase):
    def test_enable_claims(self):
        for value in (True, None, 0, "false"):
            with self.assertRaisesRegex(ValueError, MULTIDAY_COLOCATION_MODE_ERROR):
                require_no_multiday_colocation_mode(provenance={"monday_to_monday_enabled": value})

    def test_disabled_and_generic(self):
        row = {"monday_to_monday_enabled": False, "mode": "generic"}
        row["metadata"] = row
        require_no_multiday_colocation_mode(provenance=row)

    def test_nested_configuration(self):
        with self.assertRaisesRegex(ValueError, MULTIDAY_COLOCATION_MODE_ERROR):
            require_no_multiday_colocation_mode(provenance={"dependencies": [{"configuration": {
                "simulation_mode": "monday_to_monday"}}]})

    def test_resolver(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"multiday_colocation_enabled": True}}, {})
        self.assertIn(MULTIDAY_COLOCATION_MODE_ERROR, incompatible)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, MULTIDAY_COLOCATION_MODE_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                nt_scenarios=[{"mode": "monday-to-monday"}], simulation_count=0)

    def test_metadata_not_authority(self):
        result = describe_multiday_colocation_mode_boundary()
        for key in ("source_declared_enabled", "native_enabled", "native_reenable_supported",
                    "runnable", "source_evidence"):
            self.assertFalse(result[key])


if __name__ == "__main__":
    unittest.main()
