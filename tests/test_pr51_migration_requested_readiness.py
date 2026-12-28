"""PR37-281: native migration scope completion, not live readiness."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from services.system import msc_master_startup_migrations as native

class RequestedMigrationReadinessTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "master.db"
        native.apply_startup_migrations(self.path, (native.BASE,), allow_create=True)
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("INSERT INTO notes(id,body) VALUES('fixture','retain')")

    def state(self):
        with closing(sqlite3.connect(self.path)) as con:
            return (con.execute("SELECT migration_id,fingerprint FROM master_startup_migration ORDER BY migration_id").fetchall(),
                    con.execute("SELECT id,body FROM notes").fetchall(),
                    con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall())

    def test_requested_scope_contains_transitive_dependencies_not_unrequested(self):
        result = native.apply_startup_migrations(self.path, (native.LIFECYCLE,))
        r = result["requested_scope_readiness"]
        self.assertEqual(r["status"], "requested_schema_verified")
        self.assertEqual(r["requested_targets"], [native.LIFECYCLE])
        self.assertEqual(r["verified_migrations"], [native.BASE, "master.lifecycle.v1", native.LIFECYCLE])
        self.assertFalse(r["global_readiness_verified"])
        self.assertFalse(r["grants_authority"])
        self.assertNotIn(native.PROXY, r["verified_migrations"])

    def test_noop_reopen_verifies_exact_requested_scope(self):
        first = native.apply_startup_migrations(self.path, (native.LIFECYCLE,native.PROXY))
        state = self.state()
        second = native.apply_startup_migrations(self.path, (native.LIFECYCLE,native.PROXY))
        self.assertEqual(second["applied"], [])
        self.assertEqual(first["requested_scope_readiness"], second["requested_scope_readiness"])
        self.assertEqual(self.state(), state)

    def test_erased_final_checkpoint_rolls_back_step(self):
        # Disposable fault witness on the exact local native path.
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("""CREATE TRIGGER fixture_drop_receipt AFTER INSERT ON master_startup_migration
                WHEN NEW.migration_id='master.lifecycle-journal.v1'
                BEGIN DELETE FROM master_startup_migration WHERE migration_id=NEW.migration_id; END""")
        with self.assertRaisesRegex(native.MigrationError,"migration_checkpoint_not_retained"):
            native.apply_startup_migrations(self.path, (native.LIFECYCLE,))
        receipts, notes, tables = self.state()
        self.assertEqual({x[0] for x in receipts},{native.BASE,"master.lifecycle.v1"})
        self.assertEqual(notes,[("fixture","retain")])
        self.assertNotIn(("master_lifecycle_journal",),tables)

    def test_invalid_final_fingerprint_rolls_back_step(self):
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("""CREATE TRIGGER fixture_alter_receipt AFTER INSERT ON master_startup_migration
                WHEN NEW.migration_id='master.proxy-active.v1'
                BEGIN UPDATE master_startup_migration SET fingerprint='fixture-invalid'
                WHERE migration_id=NEW.migration_id; END""")
        with self.assertRaisesRegex(native.MigrationError,"migration_fingerprint_mismatch"):
            native.apply_startup_migrations(self.path,(native.PROXY,))
        receipts, notes, tables = self.state()
        self.assertEqual({x[0] for x in receipts},{native.BASE,"master.proxy-revision.v1"})
        self.assertNotIn(("master_proxy_config_active",),tables)
        self.assertEqual(notes,[("fixture","retain")])

    def test_multi_target_includes_exact_dependency_union(self):
        r = native.apply_startup_migrations(self.path,(native.PROXY,native.LIFECYCLE))["requested_scope_readiness"]
        self.assertEqual(r["requested_targets"],[native.PROXY,native.LIFECYCLE])
        self.assertEqual(r["verified_migrations"],
                         [native.BASE,"master.lifecycle.v1",native.LIFECYCLE,"master.proxy-revision.v1",native.PROXY])

    def test_final_observation_rejects_missing_required_receipt(self):
        real = native._read_checkpoints
        # Inject a stale/incomplete final observation, not an external write.
        def observe(con, ref):
            result = real(con,ref)
            if con.in_transaction and len(result)==3:
                # Distinguish final observation from per-step receipt verification
                # by counting the complete reads.
                nonlocal complete_reads
                complete_reads += 1
                if complete_reads==2:
                    result.pop(native.LIFECYCLE)
            return result
        complete_reads = 0
        with patch.object(native,"_read_checkpoints",side_effect=observe):
            with self.assertRaisesRegex(native.MigrationError,"migration_requested_scope_incomplete"):
                native.apply_startup_migrations(self.path,(native.LIFECYCLE,))
        # Each earlier committed step is retained; no blanket rollback claim.
        receipts, notes, _ = self.state()
        self.assertEqual(len(receipts),3)
        self.assertEqual(notes,[("fixture","retain")])

    def test_unrelated_existing_checkpoint_may_not_disappear_during_new_step(self):
        native.apply_startup_migrations(self.path,(native.LIFECYCLE,))
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("""CREATE TRIGGER fixture_remove_prior AFTER INSERT ON master_startup_migration
                WHEN NEW.migration_id='master.proxy-active.v1'
                BEGIN DELETE FROM master_startup_migration WHERE migration_id='master.lifecycle-journal.v1'; END""")
        with self.assertRaisesRegex(native.MigrationError,"migration_checkpoint_not_retained"):
            native.apply_startup_migrations(self.path,(native.PROXY,))
        receipts, notes, tables = self.state()
        self.assertIn(native.LIFECYCLE,{x[0] for x in receipts})
        self.assertNotIn(native.PROXY,{x[0] for x in receipts})
        self.assertNotIn(("master_proxy_config_active",),tables)
        self.assertEqual(notes,[("fixture","retain")])
