"""CAP-329: preserve historical provisional classification without replay."""
import unittest
from services.relational.msc_relational_simulator import (
    LEGACY_V3_RECLASSIFICATION_ERROR, require_no_legacy_v3_reclassification,
    summarize_legacy_v3_reclassification, summarize_legacy_v3_supersession,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver

SOURCE = "Learning_Thor_Naughty_Test_V3.0_Run_Reclassification_Receipt.md"


class LegacyV3ReclassificationTests(unittest.TestCase):
    def test_declared_receipt(self):
        for label in (SOURCE, "Protocols/" + SOURCE + "#status"):
            with self.assertRaisesRegex(ValueError, LEGACY_V3_RECLASSIFICATION_ERROR):
                require_no_legacy_v3_reclassification(label)

    def test_resolver_rejects_source(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"metadata": {"receipt_ref": SOURCE}}}, {})
        self.assertIn(LEGACY_V3_RECLASSIFICATION_ERROR, incompatible)

    def test_provisional_not_canonical(self):
        result = summarize_legacy_v3_reclassification()
        self.assertTrue(result["source_declares_raw_results_preserved"])
        self.assertEqual(result["source_classification"], "PROVISIONAL_PRE_TIMELINE_REPLAY_ARCHITECTURE_TEST")
        for key in ("source_declares_full_replay_completed", "native_execution_verified",
                    "canonical_native_run", "runnable", "source_evidence"):
            self.assertFalse(result[key])

    def test_prior_receipt_not_rewritten(self):
        before = summarize_legacy_v3_supersession()
        result = summarize_legacy_v3_reclassification()
        self.assertEqual(result["historical_successor_protocol"], "LT-NT-3.1")
        self.assertEqual(summarize_legacy_v3_supersession(), before)

    def test_generic_reference(self):
        require_no_legacy_v3_reclassification("native-reclassification")


if __name__ == "__main__":
    unittest.main()
