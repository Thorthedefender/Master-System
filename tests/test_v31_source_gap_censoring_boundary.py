"""CAP-337: a declared gap cannot be consumed as observed evidence."""
import unittest
from services.relational.msc_relational_simulator import (
    V31_SOURCE_GAP_ERROR, require_no_uncensored_source_gap,
    describe_source_gap_censoring_boundary, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver


class SourceGapCensoringBoundaryTests(unittest.TestCase):
    def test_explicit_gap(self):
        for row in ({"source_gap": True}, {"source_status": "SOURCE_GAP"},
                    {"event_status": "SOURCE_GAP / NO SYNTHETIC EVENT / NO NONCONTACT INFERENCE"}):
            with self.assertRaisesRegex(ValueError, V31_SOURCE_GAP_ERROR):
                require_no_uncensored_source_gap(provenance=row)

    def test_nested_gap(self):
        with self.assertRaisesRegex(ValueError, V31_SOURCE_GAP_ERROR):
            require_no_uncensored_source_gap(provenance={"dependencies": [{"events": [{"coverage_status": "SOURCE_GAP"}]}]})

    def test_resolver(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"source_gap": True}}, {})
        self.assertIn(V31_SOURCE_GAP_ERROR, incompatible)

    def test_core_rejects_before_sampling(self):
        with self.assertRaisesRegex(ValueError, V31_SOURCE_GAP_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                directionality_evidence={"source_status": "SOURCE_GAP"}, simulation_count=0)

    def test_gap_metadata_not_evidence(self):
        result = describe_source_gap_censoring_boundary()
        self.assertTrue(result["censored"])
        for key in ("synthetic_event_allowed", "nonoccurrence_inference_allowed", "source_evidence"):
            self.assertFalse(result[key])

    def test_generic_cycle(self):
        row = {"source_gap": False, "source_status": "OBSERVED"}
        row["metadata"] = row
        require_no_uncensored_source_gap(provenance=row)


if __name__ == "__main__":
    unittest.main()
