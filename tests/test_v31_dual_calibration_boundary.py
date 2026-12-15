"""CAP-334: declared uncompiled calibration is not runnable."""
import unittest
from services.relational.msc_relational_simulator import (
    V31_DUAL_CALIBRATION_ERROR, require_no_v31_dual_calibration,
    describe_v31_dual_calibration_boundary, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver

SOURCE = "Learning_Thor_RS_Action_Threshold_Calibration_v1.1_DUAL_TIMELINE.md"
CAL = "LT-RS-CAL-1.1-DUAL-TIMELINE"


class V31DualCalibrationBoundaryTests(unittest.TestCase):
    def test_labels(self):
        for label in (CAL, "Archive/" + SOURCE + "#status"):
            with self.assertRaisesRegex(ValueError, V31_DUAL_CALIBRATION_ERROR):
                require_no_v31_dual_calibration(label)

    def test_nested_dependency(self):
        with self.assertRaisesRegex(ValueError, V31_DUAL_CALIBRATION_ERROR):
            require_no_v31_dual_calibration(provenance={"dependencies": [{"calibration": {"version": CAL}}]})

    def test_resolver(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"calibration_id": CAL}}, {})
        self.assertIn(V31_DUAL_CALIBRATION_ERROR, incompatible)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, V31_DUAL_CALIBRATION_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                directionality_evidence={"calibration_ref": SOURCE}, simulation_count=0)

    def test_metadata_not_active(self):
        result = describe_v31_dual_calibration_boundary()
        self.assertTrue(result["source_declared_posterior_not_compiled"])
        self.assertTrue(result["legacy_route_masses_comparison_only"])
        self.assertFalse(result["native_posterior_compiled"])
        self.assertFalse(result["runnable"])

    def test_generic_cycle(self):
        row = {"calibration_id": "native-generic"}
        row["metadata"] = row
        require_no_v31_dual_calibration(provenance=row)


if __name__ == "__main__":
    unittest.main()
