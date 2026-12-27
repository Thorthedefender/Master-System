"""PR37-467 manually measured synthetic reserve threshold boundary."""
import io
import json
from contextlib import redirect_stdout
import unittest
from unittest.mock import patch
from services.system import msc_migration_disk_threshold_fixture as fixture


class MigrationDiskThresholdFixtureTests(unittest.TestCase):
    def test_three_actual_fixture_sizes_and_thresholds_preserve_source(self):
        report=fixture.measure()
        self.assertEqual(report["status"],"passed")
        self.assertEqual(len(report["cases"]),3)
        thresholds=[row["threshold_bytes"] for row in report["cases"]]
        self.assertEqual(thresholds,sorted(thresholds))
        self.assertGreater(thresholds[-1],thresholds[0])
        for row in report["cases"]:
            self.assertTrue(row["below_threshold_held"])
            self.assertTrue(row["exact_threshold_admitted"])
            self.assertTrue(row["original_bytes_and_rows_preserved"])
            self.assertTrue(row["separate_candidate_rows_preserved"])
            self.assertEqual(row["separate_candidate_migrations"],["master.base.v1"])
        self.assertTrue(report["capacity_observations_simulated"])
        self.assertFalse(report["physical_disk_filling_performed"])
        self.assertFalse(report["owner_write_authorized"])
        self.assertEqual(report["host_acceptance"]["status"],"held")

    def test_actual_unavailable_fixture_capacity_holds_without_migration(self):
        with patch.object(fixture.disk,"observe",return_value={"status":"held","required_available_bytes":None}), \
             patch.object(fixture.migration,"apply_startup_migrations") as apply:
            report=fixture.measure()
        apply.assert_not_called()
        self.assertEqual(report["status"],"held")

    def test_unexpected_admission_cannot_pass_threshold_witness(self):
        actual=fixture.migration.apply_startup_migrations
        def simulated(path,targets):
            if path.parent.name.startswith("case-"):
                return {"applied":[]}
            return actual(path,targets)
        with patch.object(fixture.migration,"apply_startup_migrations",simulated):
            report=fixture.measure()
        self.assertEqual(report["status"],"held")
        self.assertFalse(report["cases"][0]["below_threshold_held"])

    def test_cli_no_user_path_and_synthetic_evidence(self):
        out=io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(fixture.main([]),0)
        self.assertEqual(json.loads(out.getvalue())["evidence"]["evidence_class"],"synthetic_fixture")
        with patch.object(fixture,"measure") as measure:
            with self.assertRaises(SystemExit):
                fixture.main(["--source","unsupported"])
            measure.assert_not_called()
