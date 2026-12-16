"""CAP-328: historical supersession receipt is not a current runtime selector."""
import unittest
from services.relational.msc_relational_simulator import (
    LEGACY_V3_SUPERSESSION_ERROR, require_no_legacy_v3_supersession,
    summarize_legacy_v3_supersession,
)
from services.relational.msc_naughty_test_dependency_resolver import NaughtyTestDependencyResolver

SOURCE = "Learning_Thor_Naughty_Test_V3.0_Supersession_Receipt_2026-09-29.md"


class LegacyV3SupersessionTests(unittest.TestCase):
    def test_declared_source(self):
        for label in (SOURCE, "Protocols/" + SOURCE + "#section"):
            with self.assertRaisesRegex(ValueError, LEGACY_V3_SUPERSESSION_ERROR):
                require_no_legacy_v3_supersession(label)

    def test_nested_resolver_boundary(self):
        _, incompatible, _ = NaughtyTestDependencyResolver._validate_dependencies(
            {"payload": {"metadata": {"receipt_ref": SOURCE}}}, {})
        self.assertIn(LEGACY_V3_SUPERSESSION_ERROR, incompatible)

    def test_historical_not_current(self):
        result = summarize_legacy_v3_supersession()
        self.assertEqual(result["historical_successor_protocol"], "LT-NT-3.0")
        for key in ("source_declares_run_executed", "current_runtime_selected",
                    "native_execution_verified", "runnable", "source_evidence"):
            self.assertFalse(result[key])

    def test_generic_and_cycle(self):
        row = {"receipt_ref": "native-receipt"}
        row["metadata"] = row
        require_no_legacy_v3_supersession(provenance=row)


if __name__ == "__main__":
    unittest.main()
