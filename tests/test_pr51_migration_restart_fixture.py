"""PR37-383 fixed synthetic interruption matrix via native migration entrypoint."""
from contextlib import closing, redirect_stdout
import io
import json
import sqlite3
import unittest
from unittest.mock import patch

from services.system import msc_migration_restart_fixture as fixture


class MigrationRestartFixtureTests(unittest.TestCase):
    def test_each_registered_checkpoint_interrupted_and_reopened(self):
        result = fixture.measure()
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["expected_case_count"], 5)
        self.assertEqual(result["observed_case_count"], 5)
        ids = [step.migration_id for step in fixture.ordered_steps(fixture.TARGETS)]
        for index, item in enumerate(result["cases"]):
            self.assertEqual(item["step"], ids[index])
            self.assertEqual(item["after_reopen_applied"], ids[index:])
            for field in ("fixture_interruption_observed", "prior_checkpoint_prefix_preserved",
                          "interrupted_ddl_rolled_back", "original_rows_and_ids_preserved",
                          "final_receipts_verified", "idempotent_reopen", "integrity_verified"):
                self.assertIs(item[field], True)
            self.assertEqual(item["original_projection_sha256"], item["reopened_projection_sha256"])
        self.assertFalse(result["actual_process_death_verified"])
        self.assertFalse(result["actual_runtime_restart_verified"])

    def test_unobserved_interrupt_holds_and_stops_matrix(self):
        actual = fixture.apply_startup_migrations
        def ignored(path, targets):
            with closing(sqlite3.connect(path)) as con, con:
                con.execute("DROP TRIGGER fixture_interrupt_checkpoint")
            return actual(path, targets)
        with patch.object(fixture, "apply_startup_migrations", ignored):
            report = fixture.measure()
        self.assertEqual(report["status"], "held")
        self.assertEqual(report["observed_case_count"], 1)
        self.assertFalse(report["cases"][0]["fixture_interruption_observed"])

    def test_valid_database_with_changed_original_id_holds(self):
        actual = fixture.apply_startup_migrations
        def changed(path, targets):
            result = actual(path, targets)
            if result["applied"]:
                with closing(sqlite3.connect(path)) as con, con:
                    con.execute("UPDATE notes SET id='changed-fixture-id' WHERE id=(SELECT min(id) FROM notes)")
            return result
        with patch.object(fixture, "apply_startup_migrations", changed):
            report = fixture.measure()
        self.assertEqual(report["status"], "held")
        self.assertFalse(report["cases"][0]["original_rows_and_ids_preserved"])
        self.assertTrue(report["cases"][0]["integrity_verified"])
        self.assertEqual(report["observed_case_count"], 1)

    def test_pinned_schema_and_cli_hold(self):
        with patch.object(fixture.historical, "OLD_DDL_SHA256", "0"*64), \
             patch.object(fixture.tempfile, "TemporaryDirectory") as temp, redirect_stdout(io.StringIO()) as out:
            self.assertEqual(fixture.main([]), 2)
            temp.assert_not_called()
            self.assertEqual(json.loads(out.getvalue())["status"], "held")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(fixture.main([]), 0)
        report = json.loads(out.getvalue())
        self.assertEqual(report["host_acceptance"]["status"], "held")
        self.assertNotIn("fixture-notes", out.getvalue())
        with patch.object(fixture, "measure") as measure:
            with self.assertRaises(SystemExit):
                fixture.main(["--path", "not-a-fixture"])
            measure.assert_not_called()
