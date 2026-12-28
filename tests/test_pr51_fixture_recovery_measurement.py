"""Read-only measurement of the existing disposable restore drill, PR37-358."""
import unittest
import sqlite3
from contextlib import closing
from unittest.mock import patch
from services.backups import msc_fixture_restore_drill as drill


class FixtureRecoveryMeasurementTests(unittest.TestCase):
    def test_actual_fixture_measures_elapsed_and_row_differences(self):
        report = drill.run_fixture_drill()
        m = report["fixture_measurement"]
        self.assertEqual(m["status"], "measured")
        self.assertGreaterEqual(m["elapsed_monotonic_ns"], 0)
        self.assertEqual(m["source_rows"], 2)
        self.assertEqual(m["destination_rows"], 2)
        self.assertEqual(m["missing_rows"], 0)
        self.assertEqual(m["changed_rows"], 0)
        self.assertEqual(m["unexpected_rows"], 0)
        self.assertEqual(m["objective_status"], "owner_targets_not_reviewed")
        self.assertFalse(m["host_rto_rpo_verified"])

    def test_changed_row_not_reported_as_no_data_difference(self):
        original = drill._restore_fixture_copy
        def changed(data, target):
            original(data, target)
            with closing(sqlite3.connect(target)) as con, con:
                con.execute("UPDATE parent SET value='different'")
            return target.read_bytes(), False, False
        with patch.object(drill, "_restore_fixture_copy", side_effect=changed):
            report = drill.run_fixture_drill()
        self.assertEqual(report["status"], "held")
        self.assertEqual(report["fixture_measurement"]["changed_rows"], 1)
        self.assertEqual(report["fixture_measurement"]["missing_rows"], 0)

    def test_missing_and_unexpected_rows_counted_separately(self):
        original = drill._restore_fixture_copy
        def changed(data, target):
            original(data, target)
            with closing(sqlite3.connect(target)) as con, con:
                con.execute("DELETE FROM child")
                con.execute("INSERT INTO child VALUES(2,1)")
            return target.read_bytes(), False, False
        with patch.object(drill, "_restore_fixture_copy", side_effect=changed):
            report = drill.run_fixture_drill()
        m = report["fixture_measurement"]
        self.assertEqual(report["status"], "held")
        self.assertEqual(m["destination_rows"], 2)
        self.assertEqual(m["missing_rows"], 1)
        self.assertEqual(m["unexpected_rows"], 1)

    def test_clock_regression_does_not_fabricate_duration(self):
        with patch.object(drill, "monotonic_ns", side_effect=[10, 9]):
            report = drill.run_fixture_drill()
        m = report["fixture_measurement"]
        self.assertEqual(m["status"], "measurement_held")
        self.assertIsNone(m["elapsed_monotonic_ns"])
        self.assertEqual(m["objective_status"], "owner_targets_not_reviewed")
