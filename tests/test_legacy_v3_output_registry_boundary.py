"""CAP-325: historical output registry is not active report authority."""
import unittest

from services.relational.msc_forecast_simulation_firewall import (
    LEGACY_V3_OUTPUT_ERROR, require_no_legacy_v3_output_registry,
    ForecastSimulationFirewallEngine,
)

SOURCE = "Learning_Thor_Naughty_Test_V3.0_Full_Output_Registry_2026-09-29.md"


class LegacyV3OutputRegistryTests(unittest.TestCase):
    def test_declared_source_and_path(self):
        for label in (SOURCE, "Protocols/" + SOURCE + "#section",
                      "LT-NT-V3.0-2026-09-29-EOD-1M"):
            with self.assertRaisesRegex(ValueError, LEGACY_V3_OUTPUT_ERROR):
                require_no_legacy_v3_output_registry(label)

    def test_generic_native_references(self):
        require_no_legacy_v3_output_registry("native-run-123", "MSC-RELATIONAL-SIMULATOR-2.2", None)

    def test_report_boundary_before_store(self):
        engine = object.__new__(ForecastSimulationFirewallEngine)
        with self.assertRaisesRegex(ValueError, LEGACY_V3_OUTPUT_ERROR):
            engine.evaluate(relation_id="synthetic", request_id="synthetic",
                object_type="SIMULATION", authority="SIMULATOR_SANDBOX", object_ref=SOURCE)

    def test_forecast_boundary_before_store(self):
        engine = object.__new__(ForecastSimulationFirewallEngine)
        with self.assertRaisesRegex(ValueError, LEGACY_V3_OUTPUT_ERROR):
            engine.evaluate(relation_id="synthetic", request_id="synthetic",
                object_type="FORECAST", authority="FORECAST", object_ref=SOURCE)


if __name__ == "__main__":
    unittest.main()
