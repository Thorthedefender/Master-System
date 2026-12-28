"""CAP-326: legacy run-local calibration is not runnable calibration authority."""
import unittest

from services.relational.msc_relational_simulator import (
    LEGACY_V3_RUN_CALIBRATION_ERROR, require_no_legacy_v3_run_calibration,
)
from services.relational.msc_relational_calibration_registry import RelationalCalibrationRegistry
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver

SOURCE = "Learning_Thor_Naughty_Test_V3.0_Run_Local_Calibration_2026-09-29.md"


class LegacyV3RunCalibrationTests(unittest.TestCase):
    def test_source_path(self):
        for label in (SOURCE, "Protocols/" + SOURCE + "#section"):
            with self.assertRaisesRegex(ValueError, LEGACY_V3_RUN_CALIBRATION_ERROR):
                require_no_legacy_v3_run_calibration(label)

    def test_nested_provenance(self):
        with self.assertRaisesRegex(ValueError, LEGACY_V3_RUN_CALIBRATION_ERROR):
            require_no_legacy_v3_run_calibration(provenance={"metadata": {"calibration_ref": SOURCE}})

    def test_generic_reference_and_cycle(self):
        row = {"source_ref": "synthetic-calibration"}
        row["metadata"] = row
        require_no_legacy_v3_run_calibration(provenance=row)

    def test_create_profile_before_store(self):
        registry = object.__new__(RelationalCalibrationRegistry)
        with self.assertRaisesRegex(ValueError, LEGACY_V3_RUN_CALIBRATION_ERROR):
            registry.create_profile(relation_id="synthetic", version="test",
                semantic_schema="test", payload={}, source_kind="document",
                source_ref=SOURCE, source_tier="tier3", evidence_horizon_sequence=0)

    def test_resolver_incompatible(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"source_ref": SOURCE, "payload": {}}, {})
        self.assertIn(LEGACY_V3_RUN_CALIBRATION_ERROR, incompatible)


if __name__ == "__main__":
    unittest.main()
