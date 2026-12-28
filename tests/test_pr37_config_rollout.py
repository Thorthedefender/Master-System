import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.system.msc_master_config import parse_master_config
from services.system.msc_config_rollout_preview import KEYS, RolloutConflict
from services.system.msc_master_config_rollout import ConfigRolloutStore


class ConfigRolloutTests(unittest.TestCase):
    def test_atomic_revision_rollback_and_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sqlite3.connect(root/"master.db").close()
            config = parse_master_config("server_integrated", root, {})
            deps = [("healthy", True)]
            provider = lambda: deps[0]
            store = ConfigRolloutStore(root,config,"fixture",provider)
            first = store.preview({KEYS[0]:1000},expected_revision=1)
            competitor = store.preview({KEYS[0]:2000},expected_revision=1)
            self.assertEqual(store.snapshot()["revision"],1)
            receipt = store.activate(first)
            self.assertEqual(receipt["revision"],2)
            self.assertEqual(receipt["previous_committed_revision"],1)
            self.assertIsNone(receipt["last_host_verified_revision"])
            with self.assertRaises(RolloutConflict):
                store.activate(competitor)
            rollback = store.preview_rollback(expected_revision=2,target_revision=1)
            self.assertEqual(store.activate(rollback)["revision"],3)
            restored = ConfigRolloutStore(root,config,"restart",provider)
            self.assertEqual(restored.snapshot()["revision"],3)
            self.assertEqual(restored.snapshot()["limits"][KEYS[0]],config.values[KEYS[0]])
            with self.assertRaises(RolloutConflict):
                restored.activate(rollback)

    def test_injected_pointer_failure_leaves_no_partial_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sqlite3.connect(root/"master.db").close()
            store = ConfigRolloutStore(root,parse_master_config("server_integrated",root,{}),
                                      "fixture",lambda:("healthy",True))
            preview = store.preview({KEYS[0]:1000},expected_revision=1)
            with sqlite3.connect(root/"master.db") as con:
                con.execute("""CREATE TRIGGER fixture_fail BEFORE UPDATE ON master_proxy_config_active
                    BEGIN SELECT RAISE(ABORT,'fixture'); END""")
            with self.assertRaises(sqlite3.Error):
                store.activate(preview)
            self.assertEqual(store.snapshot()["revision"],1)
            with sqlite3.connect(root/"master.db") as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM master_proxy_config_revision").fetchone()[0],1)
                con.execute("DROP TRIGGER fixture_fail")
            self.assertEqual(store.activate(preview)["revision"],2)
