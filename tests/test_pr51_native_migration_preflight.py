"""PR37-382: actual startup schema admission on disposable databases."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_master_startup_migrations import (
    BASE,LIFECYCLE,PROXY,MigrationError,apply_startup_migrations)


class NativeMigrationPreflightTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/"master.db"

    def snapshot(self):
        with closing(sqlite3.connect(self.path.as_uri()+"?mode=ro",uri=True)) as c:
            return c.execute("SELECT name,type,sql FROM sqlite_master ORDER BY name").fetchall()

    def test_later_incompatible_legacy_table_denied_before_any_earlier_write(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("CREATE TABLE notes(id TEXT PRIMARY KEY, created_at TEXT, area TEXT, title TEXT, body TEXT)")
            c.execute("INSERT INTO notes VALUES('fixture','date','area','title','body')")
            c.execute("CREATE TABLE master_proxy_config_active(profile TEXT PRIMARY KEY,revision INTEGER NOT NULL)")
            c.execute("INSERT INTO master_proxy_config_active VALUES('fixture',1)")
        schema=self.snapshot()
        before=self.path.read_bytes()
        with self.assertRaisesRegex(MigrationError,"migration_schema_mismatch:master_proxy_config_active"):
            apply_startup_migrations(self.path,(LIFECYCLE,PROXY))
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(self.snapshot(),schema)
        self.assertNotIn("master_startup_migration",[r[0] for r in schema])

    def test_prior_checkpoint_and_rows_preserved_when_new_scope_is_incompatible(self):
        apply_startup_migrations(self.path,(BASE,),allow_create=True)
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("INSERT INTO notes(id,title) VALUES('fixture','title')")
            c.execute("CREATE TABLE master_proxy_config_active(profile TEXT PRIMARY KEY,revision INTEGER NOT NULL)")
        before=self.path.read_bytes()
        with self.assertRaisesRegex(MigrationError,"migration_schema_mismatch:master_proxy_config_active"):
            apply_startup_migrations(self.path,(LIFECYCLE,PROXY))
        self.assertEqual(self.path.read_bytes(),before)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute("SELECT migration_id FROM master_startup_migration").fetchall(),[(BASE,)])
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='master_lifecycle'").fetchone())
            self.assertEqual(c.execute("SELECT id,title FROM notes").fetchall(),[("fixture","title")])

    def test_wrong_later_object_type_denies_without_checkpoint(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("CREATE VIEW master_proxy_config_revision AS SELECT 1 AS fixture")
        before=self.path.read_bytes()
        with self.assertRaisesRegex(MigrationError,"migration_table_missing:master_proxy_config_revision"):
            apply_startup_migrations(self.path,(PROXY,))
        self.assertEqual(self.path.read_bytes(),before)

    def test_compatible_partial_historical_schema_still_adopted_and_reopens(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("CREATE TABLE notes(id TEXT PRIMARY KEY, created_at TEXT, area TEXT, title TEXT, body TEXT)")
            c.execute("INSERT INTO notes VALUES('fixture','date','area','title','body')")
        report=apply_startup_migrations(self.path,(LIFECYCLE,PROXY))
        self.assertEqual(len(report["applied"]),5)
        repeated=apply_startup_migrations(self.path,(LIFECYCLE,PROXY))
        self.assertEqual(repeated["applied"],[])
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute("SELECT id,body FROM notes").fetchall(),[("fixture","body")])
            self.assertEqual(c.execute("PRAGMA integrity_check(1)").fetchone(),("ok",))
