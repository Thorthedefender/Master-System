"""PR37-374 native migration reserve admission on disposable data only."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from services.system import msc_master_startup_migrations as migration
from services.system import msc_migration_disk_admission as disk


class NativeMigrationDiskAdmissionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"master.db"

    def seed(self):
        with closing(sqlite3.connect(self.path)) as conn,conn:
            conn.execute("CREATE TABLE fixture(value INTEGER)")
            conn.execute("INSERT INTO fixture VALUES(1)")

    def test_existing_store_low_space_held_before_checkpoint_or_ddl(self):
        self.seed()
        before=self.path.read_bytes()
        with patch.object(disk.shutil,"disk_usage",return_value=SimpleNamespace(free=0)):
            with self.assertRaises(migration.MigrationDiskAdmissionError) as caught:
                migration.apply_startup_migrations(self.path,(migration.BASE,))
        self.assertEqual(caught.exception.report["reason"],"disk_reserve_insufficient")
        self.assertGreater(caught.exception.report["required_available_bytes"],0)
        self.assertFalse(caught.exception.report["space_reserved"])
        self.assertEqual(self.path.read_bytes(),before)

    def test_new_file_not_created_when_minimum_reserve_unavailable(self):
        with patch.object(disk.shutil,"disk_usage",return_value=SimpleNamespace(free=0)):
            with self.assertRaises(migration.MigrationDiskAdmissionError):
                migration.apply_startup_migrations(self.path,(migration.BASE,),allow_create=True)
        self.assertFalse(self.path.exists())

    def test_estimate_includes_actual_sidecar_size_and_exact_threshold(self):
        self.path.write_bytes(b"a"*(3*1024*1024))
        side=Path(str(self.path)+"-wal")
        side.write_bytes(b"x"*(2*1024*1024))
        with patch.object(disk.shutil,"disk_usage",return_value=SimpleNamespace(free=10**10)):
            first=disk.observe(self.path)
        required=disk.RESERVE_BYTES+2*(5*1024*1024)+disk.FIXED_OVERHEAD
        self.assertEqual(first["required_available_bytes"],required)
        self.assertEqual(first["observed_sidecar_bytes"],2*1024*1024)
        with patch.object(disk.shutil,"disk_usage",return_value=SimpleNamespace(free=required)):
            self.assertEqual(disk.observe(self.path)["status"],"admitted")
        with patch.object(disk.shutil,"disk_usage",return_value=SimpleNamespace(free=required-1)):
            self.assertEqual(disk.observe(self.path)["status"],"held")
        self.assertFalse(first["physical_capacity_guaranteed"])

    def test_unavailable_metric_and_aliased_sidecar_hold(self):
        self.seed()
        with patch.object(disk.shutil,"disk_usage",side_effect=OSError("synthetic unavailable")):
            result=disk.observe(self.path)
        self.assertEqual(result["reason"],"disk_capacity_observation_unavailable")
        self.assertIsNone(result["observed_available_bytes"])
        side=Path(str(self.path)+"-wal")
        other=self.path.parent/"other"
        other.write_bytes(b"fixture")
        side.symlink_to(other)
        self.assertEqual(disk.observe(self.path)["status"],"held")
        self.assertEqual(other.read_bytes(),b"fixture")

    def test_later_capacity_loss_denies_next_pending_step_without_false_rollback(self):
        self.seed()
        admitted={"status":"admitted"}
        held={"status":"held","reason":"disk_reserve_insufficient"}
        with patch.object(migration,"migration_disk_admission",side_effect=[admitted,held]):
            with self.assertRaises(migration.MigrationDiskAdmissionError):
                migration.apply_startup_migrations(self.path,(migration.BASE,))
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(conn.execute("SELECT migration_id FROM master_startup_migration").fetchall(),[])
            self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='notes'").fetchone())
            self.assertEqual(conn.execute("SELECT value FROM fixture").fetchall(),[(1,)])

    def test_completed_reopen_does_not_require_space_for_no_pending_mutation(self):
        report=migration.apply_startup_migrations(self.path,(migration.BASE,),allow_create=True)
        self.assertEqual(report["disk_admission"]["status"],"admitted")
        with patch.object(migration,"migration_disk_admission") as observe:
            report=migration.apply_startup_migrations(self.path,(migration.BASE,))
        observe.assert_not_called()
        self.assertEqual(report["applied"],[])
        self.assertIsNone(report["disk_admission"])
