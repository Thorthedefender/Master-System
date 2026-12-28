"""Read-only SQLite integrity diagnostics, only disposable data."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from services.storage.msc_sqlite import sqlite_health


class SQLiteIntegrityTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def seed(self,path,orphan=False):
        with closing(sqlite3.connect(path)) as con,con:
            con.execute("PRAGMA foreign_keys=OFF")
            con.execute("CREATE TABLE parent(id INTEGER PRIMARY KEY)")
            con.execute("CREATE TABLE child(id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES parent(id))")
            con.execute("INSERT INTO parent VALUES (1)")
            con.execute("INSERT INTO child VALUES (1,?)",(99 if orphan else 1,))

    def test_orphan_record_never_reports_integrity_ok(self):
        path=self.root/"fixture.db"
        self.seed(path,orphan=True)
        before=path.read_bytes()
        result=sqlite_health(path)
        self.assertFalse(result["ok"])
        self.assertEqual(result["quick_check"],["ok"])
        self.assertEqual(result["foreign_key_check"],"violation")
        self.assertEqual(path.read_bytes(),before)

    def test_valid_relations_pass_both_checks_without_mutation(self):
        path=self.root/"fixture.db"
        self.seed(path)
        before=path.read_bytes()
        result=sqlite_health(path)
        self.assertTrue(result["ok"])
        self.assertEqual(result["foreign_key_check"],"ok")
        self.assertEqual(path.read_bytes(),before)

    def test_special_literal_filename_keeps_read_only_check_on_exact_file(self):
        # URI punctuation is a legitimate filename on this disposable Linux host.
        path=self.root/"fixture#review?.db"
        self.seed(path,orphan=True)
        before=path.read_bytes()
        result=sqlite_health(path)
        self.assertEqual(result["foreign_key_check"],"violation")
        self.assertFalse(result["ok"])
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(list(self.root.iterdir()),[path])

    def test_invalid_foreign_key_schema_does_not_report_success(self):
        path=self.root/"mismatch.db"
        with closing(sqlite3.connect(path)) as con,con:
            con.execute("CREATE TABLE parent(id INTEGER)")
            con.execute("CREATE TABLE child(parent_id INTEGER REFERENCES parent(id))")
        before=path.read_bytes()
        result=sqlite_health(path)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"],"sqlite_health_failed")
        self.assertEqual(path.read_bytes(),before)

    def test_corrupt_and_missing_file_remain_unavailable_no_creation(self):
        missing=self.root/"missing.db"
        self.assertFalse(sqlite_health(missing)["ok"])
        self.assertFalse(missing.exists())
        corrupt=self.root/"corrupt.db"
        corrupt.write_bytes(b"not a sqlite file")
        before=corrupt.read_bytes()
        self.assertFalse(sqlite_health(corrupt)["ok"])
        self.assertEqual(corrupt.read_bytes(),before)


if __name__=="__main__":
    unittest.main()
