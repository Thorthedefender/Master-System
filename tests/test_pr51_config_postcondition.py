"""Native configuration persistence postconditions in disposable local SQLite."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_master_config import parse_master_config
from services.system.msc_config_rollout_preview import KEYS, RolloutConflict
from services.system.msc_master_config_rollout import ConfigRolloutStore


class ConfigPostconditionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "master.db"
        sqlite3.connect(self.path).close()
        cfg = parse_master_config("server_integrated", self.root, {})
        self.store = ConfigRolloutStore(self.root, cfg, "fixture", lambda: ("healthy", True))

    def rows(self):
        with closing(sqlite3.connect(self.path)) as con:
            return (con.execute("SELECT * FROM master_proxy_config_revision ORDER BY profile,revision").fetchall(),
                    con.execute("SELECT * FROM master_proxy_config_active ORDER BY profile").fetchall())

    def install_fault(self, sql):
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute(sql)

    def first_preview(self):
        return self.store.preview({KEYS[0]: 1000}, expected_revision=1)

    def rollback_preview(self):
        self.store.activate(self.first_preview())
        return self.store.preview_rollback(expected_revision=2, target_revision=1)

    def assert_held(self, preview):
        before = self.rows()
        with self.assertRaisesRegex(RolloutConflict, "rollout_postcondition_held"):
            self.store.activate(preview)
        self.assertEqual(self.rows(), before)

    def test_new_revision_transformed_cannot_return_success(self):
        self.install_fault("""CREATE TRIGGER fixture_transform AFTER INSERT ON master_proxy_config_revision
            WHEN NEW.revision=2 BEGIN UPDATE master_proxy_config_revision SET limits_json=
            (SELECT limits_json FROM master_proxy_config_revision WHERE profile=NEW.profile AND revision=1)
            WHERE profile=NEW.profile AND revision=NEW.revision; END""")
        self.assert_held(self.first_preview())

    def test_pointer_restored_by_fault_cannot_return_success(self):
        self.install_fault("""CREATE TRIGGER fixture_pointer AFTER UPDATE ON master_proxy_config_active
            BEGIN UPDATE master_proxy_config_active SET revision=OLD.revision WHERE profile=NEW.profile; END""")
        self.assert_held(self.first_preview())

    def test_prior_committed_row_changed_during_activation_held(self):
        self.install_fault("""CREATE TRIGGER fixture_parent AFTER INSERT ON master_proxy_config_revision
            WHEN NEW.revision=2 BEGIN UPDATE master_proxy_config_revision SET limits_json=NEW.limits_json
            WHERE profile=NEW.profile AND revision=1; END""")
        self.assert_held(self.first_preview())

    def test_rollback_target_changed_at_commit_held(self):
        preview = self.rollback_preview()
        self.install_fault("""CREATE TRIGGER fixture_target AFTER INSERT ON master_proxy_config_revision
            WHEN NEW.revision=3 BEGIN UPDATE master_proxy_config_revision SET limits_json=
            (SELECT limits_json FROM master_proxy_config_revision WHERE profile=NEW.profile AND revision=2)
            WHERE profile=NEW.profile AND revision=1; END""")
        self.assert_held(preview)

    def test_rollback_receipt_transformed_to_activation_held(self):
        preview = self.rollback_preview()
        self.install_fault("""CREATE TRIGGER fixture_receipt AFTER INSERT ON master_proxy_config_revision
            WHEN NEW.revision=3 BEGIN UPDATE master_proxy_config_revision SET action='activate',rollback_target=NULL
            WHERE profile=NEW.profile AND revision=3; END""")
        self.assert_held(preview)

    def test_honest_rollback_reports_verified_local_commit_not_host_recovery(self):
        preview = self.rollback_preview()
        receipt = self.store.activate(preview)
        observed = self.store.snapshot()
        self.assertTrue(receipt["local_commit_postcondition_verified"])
        self.assertEqual(receipt["revision"], observed["revision"])
        self.assertEqual(receipt["limits"], observed["limits"])
        self.assertEqual(observed["recovery_record"]["status"], "recorded_target_matches_active")
        self.assertFalse(receipt["host_acceptance_verified"])
        self.assertFalse(observed["recovery_record"]["actual_host_recovery_verified"])
