"""PR37-493 historical base DDL and actual isolated migration/reopen witness."""
from contextlib import closing, redirect_stdout
import io
import json
import sqlite3
import unittest
from unittest.mock import patch

from services.system import msc_historical_migration_fixture as fixture


class HistoricalMigrationFixtureTests(unittest.TestCase):
    def test_actual_historical_rows_schema_and_checkpoint_reopen(self):
        report=fixture.measure()
        self.assertEqual(report["status"],"passed")
        self.assertEqual(report["historical_table_count"],13)
        self.assertEqual(report["historical_row_count"],26)
        self.assertEqual(len(report["applied_migrations"]),5)
        self.assertEqual(report["reopen_applied_new_migrations"],[])
        self.assertTrue(report["checkpoint_and_schema_version_stable"])
        self.assertTrue(report["old_source_preserved"])
        self.assertTrue(report["exact_original_rows_and_schema_preserved"])
        self.assertEqual(report["original_projection_sha256"],report["candidate_projection_sha256"])
        self.assertEqual(report["original_projection_sha256"],report["reopened_projection_sha256"])
        self.assertFalse(report["actual_runtime_restart_performed"])
        self.assertFalse(report["rollback_write_verified"])
        self.assertEqual(report["host_acceptance"]["status"],"held")

    def test_pin_mismatch_denied_before_fixture(self):
        with patch.object(fixture,"OLD_DDL_SHA256","0"*64),patch.object(fixture.tempfile,"TemporaryDirectory") as temp:
            with self.assertRaises(ValueError):
                fixture.measure()
            temp.assert_not_called()

    def test_structurally_valid_candidate_row_change_holds_even_when_integrity_passes(self):
        actual=fixture.apply_startup_migrations
        def changed(path,targets):
            result=actual(path,targets)
            if result["applied"]:
                with closing(sqlite3.connect(path)) as c,c:
                    c.execute("UPDATE notes SET title='changed fixture'")
            return result
        with patch.object(fixture,"apply_startup_migrations",changed):
            report=fixture.measure()
        self.assertEqual(report["status"],"held")
        self.assertFalse(report["exact_original_rows_and_schema_preserved"])
        self.assertTrue(report["candidate_integrity"])
        self.assertTrue(report["old_source_preserved"])

    def test_preflight_hold_stops_candidate_migrations(self):
        with patch.object(fixture,"review_historical_snapshot",return_value={"status":"held"}), \
             patch.object(fixture,"apply_startup_migrations") as apply:
            report=fixture.measure()
        self.assertEqual(report["status"],"held")
        apply.assert_not_called()

    def test_manual_cli_no_owner_input_and_evidence_scope(self):
        out=io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(fixture.main([]),0)
        report=json.loads(out.getvalue())
        self.assertEqual(report["evidence"]["evidence_class"],"synthetic_fixture")
        self.assertFalse(report["promotion_supported"])
        self.assertNotIn("fixture-notes",out.getvalue())
        with patch.object(fixture,"measure") as measure:
            with self.assertRaises(SystemExit):
                fixture.main(["--target","unsupported"])
            measure.assert_not_called()
