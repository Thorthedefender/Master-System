"""Manual native startup timing fixture with no server or external services."""
import contextlib
import io
import unittest
from unittest.mock import patch

from services.system import msc_startup_timing_fixture as timing
from services.system import msc_master_startup_migrations as migrations


class StartupTimingFixtureTests(unittest.TestCase):
    def test_actual_fresh_and_existing_store_pairs(self):
        report=timing.measure()
        self.assertEqual(report["status"],"passed")
        self.assertEqual(len(report["samples"]),3)
        self.assertFalse(report["host_startup_measured"])
        self.assertFalse(report["os_cache_coldness_verified"])
        self.assertEqual(report["host_acceptance"]["status"],"held")
        for pair in report["samples"]:
            fresh,existing=pair["fresh"],pair["existing"]
            self.assertEqual(fresh["mode"],"fresh_fixture_store")
            self.assertEqual(existing["mode"],"existing_fixture_store")
            self.assertEqual(len(fresh["applied_migrations"]),5)
            self.assertEqual(existing["applied_migrations"],[])
            self.assertTrue(pair["checkpoint_projection_stable"])
            for row in (fresh,existing):
                self.assertEqual(row["readiness_stage"],"ready_local")
                self.assertTrue(row["fixture_integrity_observed"])
                self.assertEqual(row["total_elapsed_ns"],row["migration_elapsed_ns"]+row["readiness_elapsed_ns"])
                self.assertGreater(row["migration_elapsed_ns"],0)

    def test_native_migration_denial_stops_before_readiness(self):
        with patch.object(migrations,"apply_startup_migrations",side_effect=migrations.MigrationError("fixture")),patch.object(timing,"BootReadiness") as boot:
            report=timing.measure()
        self.assertEqual(report["status"],"held")
        self.assertEqual(report["samples"],[])
        boot.assert_not_called()
        self.assertNotIn("timing_summary",report)

    def test_failed_readiness_does_not_report_pass(self):
        actual=timing.BootReadiness
        def held(entrypoint,root):
            return actual(entrypoint,root,checker=lambda *_:[])
        with patch.object(timing,"BootReadiness",side_effect=held):
            report=timing.measure()
        self.assertEqual(report["status"],"held")
        self.assertEqual(len(report["samples"]),1)
        self.assertEqual(report["samples"][0]["fresh"]["readiness_stage"],"degraded")
        self.assertNotIn("timing_summary",report)

    def test_unreviewed_paths_or_counts_are_not_cli_inputs(self):
        with contextlib.redirect_stderr(io.StringIO()),patch.object(timing,"measure") as measure:
            for args in (["--path","anything"],["--repetitions","1000"]):
                with self.assertRaises(SystemExit) as error:
                    timing.main(args)
                self.assertEqual(error.exception.code,2)
            measure.assert_not_called()
