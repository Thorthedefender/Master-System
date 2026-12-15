"""CAP-327: historical manifest claims remain non-executable and unverified."""
import copy
import unittest

from services.relational.msc_relational_simulator import (
    LEGACY_V3_MANIFEST_ERROR, require_no_legacy_v3_manifest,
    summarize_historical_run_manifest,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver

SOURCE = "Learning_Thor_Naughty_Test_V3.0_Run_Manifest_2026-09-29.json"


class LegacyV3ManifestTests(unittest.TestCase):
    def test_declared_source_and_path(self):
        for label in (SOURCE, "Protocols/" + SOURCE + "#section"):
            with self.assertRaisesRegex(ValueError, LEGACY_V3_MANIFEST_ERROR):
                require_no_legacy_v3_manifest(label)

    def test_resolver_incompatible(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"metadata": {"manifest_ref": SOURCE}}}, {})
        self.assertIn(LEGACY_V3_MANIFEST_ERROR, incompatible)

    def test_claims_not_proof_and_input_unchanged(self):
        item = {"simulations": 12, "blocks": 3, "block_size": 4, "seed": 7,
                "fatal_errors": 0, "master_wall_mutated": False,
                "full_raw_timeline_replay": "DEFERRED", "extra": "synthetic"}
        original = copy.deepcopy(item)
        result = summarize_historical_run_manifest(item)
        self.assertTrue(result["draw_count_arithmetic_consistent"])
        self.assertTrue(result["raw_replay_declared_deferred"])
        self.assertTrue(result["zero_mutation_claim"])
        for key in ("native_execution_verified", "native_replay_verified",
                    "native_zero_mutation_verified", "runnable", "source_evidence"):
            self.assertFalse(result[key])
        self.assertNotIn("extra", result)
        self.assertEqual(item, original)

    def test_bad_counts_and_boolean_not_integer(self):
        for count in (True, 0, -1, 11, "12"):
            result = summarize_historical_run_manifest(
                {"simulations": count, "blocks": 3, "block_size": 4})
            self.assertFalse(result["draw_count_arithmetic_consistent"])

    def test_missing_fields_are_not_claims(self):
        result = summarize_historical_run_manifest({})
        for key, value in result.items():
            if key != "schema":
                self.assertFalse(value)

    def test_generic_native_reference(self):
        require_no_legacy_v3_manifest("native-manifest.json", provenance={"source_ref": "native"})


if __name__ == "__main__":
    unittest.main()
