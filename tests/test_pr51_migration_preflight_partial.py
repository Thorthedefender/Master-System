"""PR37-382 independent synthetic historical schema review."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_master_migration_preflight import review_historical_snapshot
from services.system.msc_master_startup_migrations import BASE, PROXY, LIFECYCLE, _CATALOG, MigrationError, apply_startup_migrations


class MigrationPreflightTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "master.db"
        with closing(sqlite3.connect(self.path)) as con, con:
            for ddl in _CATALOG[BASE].statements:
                con.execute(ddl)
            con.execute("INSERT INTO notes(id,title) VALUES('one','synthetic-private-note')")

    def review(self, targets=(BASE, PROXY)):
        before = self.path.read_bytes()
        result = review_historical_snapshot(before, targets)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertNotIn("synthetic-private-note", str(result))
        self.assertNotIn(str(self.path), str(result))
        for key in ("migration_performed", "live_host_verified", "grants_authority"):
            self.assertFalse(result[key])
        return result

    def execute(self, *sql):
        with closing(sqlite3.connect(self.path)) as con, con:
            for statement in sql:
                con.execute(statement)

    def find(self, result, table):
        return next(row for row in result["tables"] if row["table"] == table)

    def test_legacy_complete_inventory_and_order(self):
        result = self.review()
        self.assertEqual(result["status"], "inventory_reviewed")
        self.assertFalse(result["checkpoint_present"])
        self.assertEqual(result["ordered_migrations"], [BASE, "master.proxy-revision.v1", PROXY])
        self.assertEqual(len(result["tables"]), 15)
        self.assertEqual(self.find(result, "notes")["row_count"], 1)
        self.assertEqual(self.find(result, "master_proxy_config_active")["state"], "planned_creation")
        self.assertIsNone(self.find(result, "master_proxy_config_active")["row_count"])

    def test_missing_legacy_column_is_held_with_existing_count(self):
        self.execute("ALTER TABLE notes DROP COLUMN body")
        result = self.review()
        row = self.find(result, "notes")
        self.assertEqual(result["status"], "held")
        self.assertFalse(row["columns_match"])
        self.assertEqual(row["row_count"], 1)
        # Existing registry independently refuses to adopt this historical fixture.
        with self.assertRaisesRegex(MigrationError, "migration_schema_mismatch:notes"):
            apply_startup_migrations(self.path, (BASE,))
        with closing(sqlite3.connect(self.path)) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM notes").fetchone()[0], 1)

    def test_missing_legacy_table_not_zero_or_planned(self):
        self.execute("DROP TABLE tasks")
        result = self.review()
        row = self.find(result, "tasks")
        self.assertEqual(result["status"], "held")
        self.assertEqual(row["state"], "required_legacy_table_missing")
        self.assertIsNone(row["row_count"])

    def test_wrong_object_type_held_without_reading_view(self):
        self.execute("DROP TABLE tasks", "CREATE VIEW tasks AS SELECT * FROM notes")
        result = self.review()
        self.assertEqual(result["status"], "held")
        self.assertEqual(self.find(result, "tasks")["state"], "wrong_object_type")
        self.assertIsNone(self.find(result, "tasks")["row_count"])

    def test_missing_required_unique_key(self):
        self.execute("CREATE TABLE master_lifecycle_journal (receipt_id INTEGER PRIMARY KEY AUTOINCREMENT, generation INTEGER NOT NULL, entrypoint TEXT NOT NULL, stage TEXT NOT NULL, reason TEXT NOT NULL, recorded_ms INTEGER NOT NULL, active_requests INTEGER NOT NULL, recovered_stage TEXT)")
        result = self.review((LIFECYCLE,))
        row = self.find(result, "master_lifecycle_journal")
        self.assertEqual(result["status"], "held")
        self.assertTrue(row["columns_match"])
        self.assertFalse(row["required_unique_keys_match"])

    def test_missing_required_foreign_key(self):
        self.execute("CREATE TABLE master_proxy_config_active (profile TEXT PRIMARY KEY, revision INTEGER NOT NULL)")
        result = self.review()
        self.assertEqual(result["status"], "held")
        self.assertFalse(self.find(result, "master_proxy_config_active")["foreign_keys_match"])

    def test_checkpoint_fingerprint_mismatch(self):
        apply_startup_migrations(self.path, (BASE,))
        first = self.review()
        self.assertEqual(first["status"], "inventory_reviewed")
        self.assertTrue(first["checkpoint_present"])
        self.execute("UPDATE master_startup_migration SET fingerprint='invalid'")
        result = self.review()
        self.assertEqual(result["status"], "held")
        self.assertEqual(result["reason"], "invalid_checkpoint_or_applied_schema")

    def test_invalid_snapshot_and_targets(self):
        for data in (b"", b"not a database", b"SQLite format 3\x00" + b"x"*100):
            result = review_historical_snapshot(data, (BASE,))
            self.assertEqual(result["status"], "held")
        data = self.path.read_bytes()
        for targets in ((), ("not-declared",), (BASE,BASE), [BASE]):
            self.assertEqual(review_historical_snapshot(data, targets)["reason"], "invalid_targets")


if __name__ == "__main__":
    unittest.main()
