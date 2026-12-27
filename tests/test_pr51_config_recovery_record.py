"""Read-only native rollback revision evidence on disposable local stores."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_master_config import parse_master_config
from services.system.msc_config_rollout_preview import KEYS, RolloutConflict
from services.system.msc_master_config_rollout import ConfigRolloutStore

class ConfigRecoveryRecordTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.path=self.root/"master.db"
        sqlite3.connect(self.path).close()
        self.config=parse_master_config("server_integrated",self.root,{})
        self.store=ConfigRolloutStore(self.root,self.config,"fixture",lambda:("healthy",True))

    def test_actual_failed_activation_retains_prior_and_explicit_rollback_records_match(self):
        original=self.store.snapshot()
        preview=self.store.preview({KEYS[0]:1000},expected_revision=1)
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("CREATE TRIGGER fixture_fail BEFORE UPDATE ON master_proxy_config_active BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.Error):
            self.store.activate(preview)
        self.assertEqual(self.store.snapshot(),original)
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("DROP TRIGGER fixture_fail")
        self.store.activate(preview)
        rollback=self.store.preview_rollback(expected_revision=2,target_revision=1)
        self.store.activate(rollback)
        reopened=ConfigRolloutStore(self.root,self.config,"new-fixture",lambda:("healthy",True))
        active=reopened.snapshot()
        self.assertEqual(active["revision"],3)
        self.assertEqual(active["limits"],original["limits"])
        receipt=active["recovery_record"]
        self.assertEqual(receipt["status"],"recorded_target_matches_active")
        self.assertEqual(receipt["recorded_parent_revision"],2)
        self.assertEqual(receipt["recorded_rollback_target"],1)
        self.assertTrue(receipt["target_limits_match"])
        self.assertFalse(receipt["actual_host_recovery_verified"])
        self.assertFalse(receipt["grants_authority"])

    def test_old_rollback_preview_held_after_newer_activation(self):
        self.store.activate(self.store.preview({KEYS[0]:1000},expected_revision=1))
        rollback=self.store.preview_rollback(expected_revision=2,target_revision=1)
        self.store.activate(self.store.preview({KEYS[0]:2000},expected_revision=2))
        before=self.store.snapshot()
        with self.assertRaises(RolloutConflict):
            self.store.activate(rollback)
        self.assertEqual(self.store.snapshot(),before)
        self.assertEqual(before["recovery_record"]["status"],"not_a_recorded_rollback")

    def test_malformed_historical_target_held_without_overwriting_active(self):
        self.store.activate(self.store.preview({KEYS[0]:1000},expected_revision=1))
        self.store.activate(self.store.preview_rollback(expected_revision=2,target_revision=1))
        active=self.store.snapshot()
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("UPDATE master_proxy_config_revision SET limits_json='malformed' WHERE revision=1")
        before=self.path.read_bytes()
        report=self.store.snapshot()
        self.assertEqual(report["revision"],3)
        self.assertEqual(report["limits"],active["limits"])
        self.assertEqual(report["recovery_record"]["status"],"recovery_record_held")
        self.assertIsNone(report["recovery_record"]["target_limits_match"])
        self.assertEqual(self.path.read_bytes(),before)
