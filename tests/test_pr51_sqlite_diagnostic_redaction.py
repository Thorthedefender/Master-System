"""PR37-392: exact storage health reports never emit fixture-private text."""
from contextlib import closing
from pathlib import Path
import hashlib
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from services.storage.msc_sqlite import sqlite_health, MAX_REDACTED_TABLE_MARKERS

SECRET = "synthetic-private-marker-392"

class SQLiteDiagnosticRedactionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/(SECRET+".sqlite3")

    def assert_redacted(self, report):
        self.assertNotIn(SECRET, json.dumps(report))
        self.assertTrue(report["diagnostic_redacted"])
        self.assertEqual(report["path"],"<redacted>")
        unsigned=dict(report)
        digest=unsigned.pop("diagnostic_sha256")
        raw=json.dumps(unsigned,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
        self.assertEqual(digest,hashlib.sha256(raw).hexdigest())

    def test_success_redacts_path_identifiers_and_payload(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute(f'CREATE TABLE "{SECRET}" (value TEXT)')
            c.execute(f'INSERT INTO "{SECRET}" VALUES (?)',(SECRET,))
        before=self.path.read_bytes()
        report=sqlite_health(self.path)
        self.assertTrue(report["ok"])
        self.assertEqual(report["tables"],["<redacted>"])
        self.assertEqual(report["table_count"],1)
        self.assertEqual(report["quick_check"],["ok"])
        self.assert_redacted(report)
        self.assertEqual(self.path.read_bytes(),before)

    def test_raw_quick_check_diagnostic_is_held_not_emitted(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute(f'CREATE TABLE "{SECRET}" (value INTEGER CHECK (value>0))')
            c.execute("PRAGMA ignore_check_constraints=ON")
            c.execute(f'INSERT INTO "{SECRET}" VALUES (0)')
        with closing(sqlite3.connect(self.path)) as c:
            raw=c.execute("PRAGMA quick_check(1)").fetchone()[0]
            self.assertIn(SECRET,raw)
        before=self.path.read_bytes()
        # SQLite versions may omit CHECK-expression tests in a readonly
        # connection. Inject the observed raw diagnostic at the actual
        # inspection-result boundary, leaving every other SQL read native.
        native_connect=sqlite3.connect
        class Result:
            def fetchall(self):
                return [(raw,)]
        class Connection:
            def __init__(self, *args, **kwargs):
                object.__setattr__(self,"native",native_connect(*args,**kwargs))
            def __getattr__(self,key):
                return getattr(self.native,key)
            def __setattr__(self,key,value):
                setattr(self.native,key,value)
            def execute(self,sql,*args):
                if sql=="PRAGMA quick_check(1)":
                    return Result()
                return self.native.execute(sql,*args)
        with patch("services.storage.msc_sqlite.sqlite3.connect",side_effect=Connection):
            report=sqlite_health(self.path)
        self.assertFalse(report["ok"])
        self.assertEqual(report["quick_check"],["violation"])
        self.assert_redacted(report)
        self.assertEqual(self.path.read_bytes(),before)

    def test_raw_sqlite_exception_redacted_and_hash_verified(self):
        self.path.touch()
        with patch("services.storage.msc_sqlite.sqlite3.connect",side_effect=sqlite3.OperationalError(SECRET)):
            report=sqlite_health(self.path)
        self.assertFalse(report["ok"])
        self.assertEqual(report["error"],"sqlite_health_failed")
        self.assert_redacted(report)

    def test_missing_and_os_error_reports_are_redacted(self):
        missing=sqlite_health(self.path)
        self.assertEqual(missing["error"],"database_missing")
        self.assertFalse(self.path.exists())
        self.assert_redacted(missing)
        with patch("services.storage.msc_sqlite.Path.is_file",side_effect=OSError(SECRET)):
            report=sqlite_health(self.path)
        self.assertIsNone(report["exists"])
        self.assertFalse(report["ok"])
        self.assert_redacted(report)

    def test_inventory_is_bounded_and_count_remains_exact(self):
        count=MAX_REDACTED_TABLE_MARKERS+3
        with closing(sqlite3.connect(self.path)) as c,c:
            for n in range(count):
                c.execute(f'CREATE TABLE "{SECRET}-{n}" (value INTEGER)')
        report=sqlite_health(self.path)
        self.assertTrue(report["ok"])
        self.assertEqual(report["table_count"],count)
        self.assertEqual(len(report["tables"]),MAX_REDACTED_TABLE_MARKERS)
        self.assertTrue(report["table_list_truncated"])
        self.assert_redacted(report)


    def test_real_malformed_fk_schema_error_is_redacted(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute(f'CREATE TABLE "{SECRET}" (value INTEGER)')
            c.execute(f'CREATE TABLE child (parent INTEGER REFERENCES "{SECRET}"(value))')
        with closing(sqlite3.connect(self.path)) as c:
            with self.assertRaises(sqlite3.OperationalError) as raw:
                c.execute("PRAGMA foreign_key_check").fetchone()
            self.assertIn(SECRET,str(raw.exception))
        report=sqlite_health(self.path)
        self.assertFalse(report["ok"])
        self.assertEqual(report["error"],"sqlite_health_failed")
        self.assert_redacted(report)
