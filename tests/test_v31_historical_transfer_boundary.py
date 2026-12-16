"""CAP-336: unverified historical transfer is not calibration authority."""
import unittest
from services.relational.msc_relational_simulator import (
    V31_HISTORICAL_TRANSFER_ERROR, require_no_unverified_v31_historical_transfer,
    describe_v31_historical_transfer_boundary, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver


class V31HistoricalTransferBoundaryTests(unittest.TestCase):
    def test_explicit_weight_rejected(self):
        for weight in (0, 0.5, 1, None):
            with self.assertRaisesRegex(ValueError, V31_HISTORICAL_TRANSFER_ERROR):
                require_no_unverified_v31_historical_transfer(provenance={"HistoricalTransferWeight": weight})

    def test_nested_receipt(self):
        with self.assertRaisesRegex(ValueError, V31_HISTORICAL_TRANSFER_ERROR):
            require_no_unverified_v31_historical_transfer(provenance={"dependencies": [{"metadata": {
                "v31_historical_transfer_receipt": {"verified": True}}}]})

    def test_resolver(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"historical_transfer_weight": 0.5}}, {})
        self.assertIn(V31_HISTORICAL_TRANSFER_ERROR, incompatible)

    def test_nested_directionality_weight_is_rejected_at_dependency_resolution(self):
        profile = {"payload": {"directionality_evidence": {"historical_transfer_weight": 0.25}}}
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(profile, {})
        self.assertIn(V31_HISTORICAL_TRANSFER_ERROR, incompatible)
        with self.assertRaisesRegex(ValueError, V31_HISTORICAL_TRANSFER_ERROR):
            require_no_unverified_v31_historical_transfer(provenance=profile)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, V31_HISTORICAL_TRANSFER_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                directionality_evidence={"v31_historical_transfer_weight": 0.5},
                simulation_count=0)

    def test_metadata_not_authority(self):
        result = describe_v31_historical_transfer_boundary()
        self.assertTrue(result["historical_and_live_lanes_separate"])
        self.assertTrue(result["native_transfer_validation_required"])
        for key in ("caller_declared_weight_authoritative", "native_transfer_validated",
                    "runnable", "source_evidence"):
            self.assertFalse(result[key])

    def test_generic_cycle(self):
        row = {"generic_weight": 0.5}
        row["metadata"] = row
        require_no_unverified_v31_historical_transfer(provenance=row)


if __name__ == "__main__":
    unittest.main()
