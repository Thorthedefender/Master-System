"""CAP-323: reject declared superseded protocol at simulator input boundaries."""
import unittest

from services.relational.msc_relational_simulator import (
    LEGACY_V3_PROTOCOL_ERROR, require_no_legacy_v3_protocol, run_full_simulation,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver


class LegacyV3ProtocolTests(unittest.TestCase):
    def test_protocol_id_and_source(self):
        for label in ("LT-NT-3.0", "Protocols/Learning_Thor_Naughty_Test_Protocol_v3.0_COMPLETE.md"):
            with self.assertRaisesRegex(ValueError, LEGACY_V3_PROTOCOL_ERROR):
                require_no_legacy_v3_protocol(label)

    def test_nested_and_cycle(self):
        row = {"metadata": {"protocol_id": "LT-NT-3.0"}}
        row["provenance"] = row
        with self.assertRaisesRegex(ValueError, LEGACY_V3_PROTOCOL_ERROR):
            require_no_legacy_v3_protocol(provenance=row)

    def test_unrelated_protocol(self):
        require_no_legacy_v3_protocol("MSC-V2.2", provenance={"protocol_id": "LT-NT-3.1"})

    def test_dependency_incompatible(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"protocol_id": "LT-NT-3.0"}}, {})
        self.assertIn(LEGACY_V3_PROTOCOL_ERROR, incompatible)

    def test_core_blocks_before_numeric_validation(self):
        with self.assertRaisesRegex(ValueError, LEGACY_V3_PROTOCOL_ERROR):
            run_full_simulation(evidence_fingerprint="synthetic", s_lattice=[], r_lattice=[],
                s_output_triangular=[], r_output_triangular=[], initiator_alpha={},
                driver_alpha={}, primary_initiator="", mechanics_beta={},
                historical_frontiers={}, current_frontiers={}, gate_state={},
                protocol_id="LT-NT-3.0", simulation_count=0)


if __name__ == "__main__":
    unittest.main()
