"""PR37-372 actual pre-migration integrity gate on disposable SQLite files."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from services.system import msc_master_startup_migrations as migration


class NativeMigrationIntegrityTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/"master.db"

    def test_check_violation_held_before_any_checkpoint_write(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("CREATE TABLE fixture(value INTEGER CHECK(value>0))")
            c.execute("PRAGMA ignore_check_constraints=ON")
            c.execute("INSERT INTO fixture VALUES(-1)")
        before=self.path.read_bytes()
        with self.assertRaisesRegex(migration.MigrationError,"integrity_preflight_violation"):
            migration.apply_startup_migrations(self.path,(migration.BASE,))
        self.assertEqual(self.path.read_bytes(),before)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute("SELECT value FROM fixture").fetchall(),[(-1,)])
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='master_startup_migration'").fetchone())

    def test_foreign_key_violation_blocks_pending_migration_and_preserves_rows(self):
        migration.apply_startup_migrations(self.path,(migration.BASE,),allow_create=True)
        with closing(sqlite3.connect(self.path)) as c,c:
            for step in migration.ordered_steps((migration.PROXY,)):
                if step.migration_id!=migration.BASE:
                    for ddl in step.statements:
                        c.execute(ddl)
            c.execute("INSERT INTO master_proxy_config_active VALUES('fixture',99)")
        before=self.path.read_bytes()
        with self.assertRaisesRegex(migration.MigrationError,"integrity_preflight_foreign_key_violation"):
            migration.apply_startup_migrations(self.path,(migration.PROXY,))
        self.assertEqual(self.path.read_bytes(),before)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute("SELECT migration_id FROM master_startup_migration").fetchall(),[(migration.BASE,)])

    def test_integrity_work_budget_held_without_checkpoint(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("CREATE TABLE fixture(value INTEGER)")
            c.execute("INSERT INTO fixture VALUES(1)")
        before=self.path.read_bytes()
        with patch.object(migration,"INTEGRITY_PROGRESS_INTERVAL",1),patch.object(migration,"INTEGRITY_PROGRESS_BUDGET",1):
            with self.assertRaisesRegex(migration.MigrationError,"integrity_preflight_budget_exceeded"):
                migration.apply_startup_migrations(self.path,(migration.BASE,))
        self.assertEqual(self.path.read_bytes(),before)

    def test_competing_writer_denies_before_any_migration_effect(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("CREATE TABLE fixture(value INTEGER)")
            c.execute("INSERT INTO fixture VALUES(1)")
        before=self.path.read_bytes()
        with closing(sqlite3.connect(self.path)) as competing:
            competing.execute("BEGIN IMMEDIATE")
            with self.assertRaises(sqlite3.OperationalError):
                migration.apply_startup_migrations(self.path,(migration.BASE,))
            competing.rollback()
        self.assertEqual(self.path.read_bytes(),before)

    def test_independent_fixture_change_between_commits_rechecks_integrity(self):
        with closing(sqlite3.connect(self.path)) as con,con:
            con.execute("CREATE TABLE fixture(value INTEGER CHECK(value>0))")
            con.execute("INSERT INTO fixture VALUES(1)")
        connect=sqlite3.connect
        changed=[]
        owner=self
        class Wrap:
            def __init__(self,con): self.con=con
            def __getattr__(self,name): return getattr(self.con,name)
            def __enter__(self): self.con.__enter__(); return self
            def __exit__(self,*exc):
                result=self.con.__exit__(*exc)
                if exc[0] is None and not changed:
                    with closing(connect(owner.path)) as other,other:
                        other.execute("PRAGMA ignore_check_constraints=ON")
                        other.execute("INSERT INTO fixture VALUES(-1)")
                    changed.append(True)
                return result
        def open_fixture(path,*args,**kwargs):
            con=connect(path,*args,**kwargs)
            return Wrap(con) if str(path).startswith(owner.path.as_uri()+"?mode=") else con
        with patch.object(migration.sqlite3,"connect",open_fixture):
            with self.assertRaisesRegex(migration.MigrationError,"integrity_preflight_violation"):
                migration.apply_startup_migrations(self.path,(migration.BASE,))
        self.assertEqual(changed,[True])
        with closing(connect(self.path)) as con:
            self.assertEqual(con.execute("SELECT migration_id FROM master_startup_migration").fetchall(),[])
            self.assertIsNone(con.execute("SELECT name FROM sqlite_master WHERE name='notes'").fetchone())

    def test_healthy_migration_read_policy_restored_and_completed_reopen_no_new_check(self):
        first=migration.apply_startup_migrations(self.path,(migration.BASE,),allow_create=True)
        self.assertEqual(first["applied"],[migration.BASE])
        with patch.object(migration,"_preflight_integrity") as check:
            second=migration.apply_startup_migrations(self.path,(migration.BASE,))
        check.assert_not_called()
        self.assertEqual(second["applied"],[])
        with closing(sqlite3.connect(self.path)) as con:
            self.assertEqual(con.execute("PRAGMA integrity_check(1)").fetchone(),("ok",))
