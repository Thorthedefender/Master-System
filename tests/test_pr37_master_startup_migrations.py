"""PR37-034: native schema adoption, crash boundary and dependency fixtures."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from services.system.msc_master_startup_migrations import (
    BASE, LIFECYCLE, PROXY, Migration, MigrationError, apply_startup_migrations, ordered_steps)
from services.system.msc_master_lifecycle import LifecycleCoordinator


def rows(path):
    with closing(sqlite3.connect(path)) as con:
        return con.execute("SELECT * FROM master_startup_migration ORDER BY migration_id").fetchall()


class StartupMigrationTests(unittest.TestCase):
    def test_dependency_catalog_rejects_cycle_duplicate_missing_and_unknown(self):
        for steps in ((Migration("a", ("b",), ()), Migration("b", ("a",), ())),
                      (Migration("a", (), ()), Migration("a", (), ())),
                      (Migration("a", ("missing",), ()),)):
            with self.assertRaises(MigrationError):
                ordered_steps(("a",), steps)
        with self.assertRaises(MigrationError):
            ordered_steps(("missing",))
        self.assertEqual([step.migration_id for step in ordered_steps((LIFECYCLE, PROXY))],
                         [BASE, "master.lifecycle.v1", LIFECYCLE, "master.proxy-revision.v1", PROXY])

    def test_legacy_rows_preserved_and_repeated_boot_no_schema_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            with closing(sqlite3.connect(path)) as con, con:
                con.execute("CREATE TABLE notes(id TEXT PRIMARY KEY, created_at TEXT, area TEXT, title TEXT, body TEXT)")
                con.execute("INSERT INTO notes VALUES('old','date','area','title','body')")
                con.execute("CREATE TABLE master_lifecycle(singleton INTEGER PRIMARY KEY,generation INTEGER,entrypoint TEXT,stage TEXT,recovered_stage TEXT)")
                con.execute("INSERT INTO master_lifecycle VALUES(1,7,'server','stopped',NULL)")
            first = apply_startup_migrations(path, (LIFECYCLE, PROXY))
            self.assertEqual(len(first["applied"]), 5)
            before = rows(path)
            with closing(sqlite3.connect(path)) as con:
                version = con.execute("PRAGMA schema_version").fetchone()
            second = apply_startup_migrations(path, (LIFECYCLE, PROXY))
            self.assertEqual(second["applied"], [])
            self.assertEqual(len(second["already_applied"]), 5)
            self.assertEqual(rows(path), before)
            with closing(sqlite3.connect(path)) as con:
                self.assertEqual(con.execute("PRAGMA schema_version").fetchone(), version)
                self.assertEqual(con.execute("SELECT body FROM notes").fetchone()[0], "body")
                self.assertEqual(con.execute("SELECT generation FROM master_lifecycle").fetchone()[0], 7)
            life = LifecycleCoordinator(tmp, "server")
            self.assertEqual(life.generation, 8)
            self.assertEqual(rows(path), before)

    def test_interrupted_step_rolls_back_ddl_and_resumes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            apply_startup_migrations(path, (BASE,), allow_create=True)
            with closing(sqlite3.connect(path)) as con, con:
                con.execute("CREATE TRIGGER interrupt_migration BEFORE INSERT ON master_startup_migration WHEN NEW.migration_id='master.lifecycle-journal.v1' BEGIN SELECT RAISE(ABORT,'interrupted'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                apply_startup_migrations(path, (LIFECYCLE,))
            before = rows(path)
            self.assertEqual({row[0] for row in before}, {BASE, "master.lifecycle.v1"})
            with closing(sqlite3.connect(path)) as con, con:
                self.assertIsNone(con.execute("SELECT name FROM sqlite_master WHERE name='master_lifecycle_journal'").fetchone())
                con.execute("DROP TRIGGER interrupt_migration")
            result = apply_startup_migrations(path, (LIFECYCLE,))
            self.assertEqual(result["applied"], [LIFECYCLE])
            self.assertEqual([row for row in rows(path) if row[0] != LIFECYCLE], before)

    def test_bad_schema_not_adopted_and_not_repaired_implicitly(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            with closing(sqlite3.connect(path)) as con, con:
                con.execute("CREATE TABLE notes(id TEXT PRIMARY KEY, body TEXT)")
                con.execute("INSERT INTO notes VALUES('old','keep')")
            before=path.read_bytes()
            with self.assertRaisesRegex(MigrationError, "migration_schema_mismatch:notes"):
                apply_startup_migrations(path, (BASE,))
            self.assertEqual(path.read_bytes(),before)
            with closing(sqlite3.connect(path)) as con:
                self.assertIsNone(con.execute("SELECT name FROM sqlite_master WHERE name='master_startup_migration'").fetchone())
                self.assertEqual(con.execute("SELECT * FROM notes").fetchall(), [("old", "keep")])
                self.assertIsNone(con.execute("SELECT name FROM sqlite_master WHERE name='decisions'").fetchone())

    def test_checkpoint_drift_unknown_and_missing_dependency_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            apply_startup_migrations(path, (BASE,), allow_create=True)
            apply_startup_migrations(path, (LIFECYCLE,))
            for sql, args, error in (
                ("UPDATE master_startup_migration SET fingerprint='wrong' WHERE migration_id=?", (BASE,), "fingerprint"),
                ("INSERT INTO master_startup_migration VALUES('future','hash',0)", (), "unknown_applied"),
                ("DELETE FROM master_startup_migration WHERE migration_id=?", (BASE,), "dependency_missing"),
                ("DROP TABLE master_lifecycle_journal", (), "table_missing"),
            ):
                with self.subTest(error=error):
                    with closing(sqlite3.connect(path)) as original, closing(sqlite3.connect(":memory:")) as backup:
                        original.backup(backup)
                        with original:
                            original.execute(sql,args)
                        before = rows(path)
                        with self.assertRaisesRegex(MigrationError, error):
                            apply_startup_migrations(path, (PROXY,))
                        self.assertEqual(rows(path), before)
                        backup.backup(original)

    def test_missing_store_is_not_created_except_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            with self.assertRaises(sqlite3.OperationalError):
                apply_startup_migrations(path, (LIFECYCLE,))
            self.assertFalse(path.exists())
            with self.assertRaises(MigrationError):
                apply_startup_migrations(path, (PROXY,), allow_create=True)
            self.assertFalse(path.exists())

    def test_aliased_store_rejected(self):
        from services.system.msc_master_ownership import OwnershipError
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            other = Path(tmp) / "other.db"
            sqlite3.connect(other).close()
            try:
                path.symlink_to(other)
            except (OSError, NotImplementedError):
                self.skipTest("symlink unavailable")
            with self.assertRaises(OwnershipError):
                apply_startup_migrations(path, (BASE,), allow_create=True)
            with closing(sqlite3.connect(other)) as con:
                self.assertEqual(con.execute("SELECT name FROM sqlite_master").fetchall(), [])
