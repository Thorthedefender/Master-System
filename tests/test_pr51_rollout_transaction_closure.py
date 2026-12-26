"""Synthetic tests of existing numeric resource-limit review and durable storage.
No server, peer, actual runtime, external requests or real configuration.
"""
import ast
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_config_rollout_preview import KEYS, RolloutConflict, dependency_signature
from services.system.msc_master_config import parse_master_config
from services.system.msc_master_config_rollout import ConfigRolloutStore

ROOT = Path(__file__).resolve().parents[1]


class RolloutFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "master.db"
        sqlite3.connect(self.path).close()
        self.config = parse_master_config("server_integrated", self.root, {})
        self.clock = [0.0]
        self.boot = {"stage": "ready_local", "local_mutation_boot_gate_open": True}
        self.inventory = {"components": [
            {"id": "master.db", "storage": "present"},
            *[{"id": name, "configured": True, "reachability": "reachable", "health": "healthy"}
              for name in ("msc-ingest-node", "msc-receipt-sandbox")],
        ]}
        self.store = self.open_fixture()

    def open_fixture(self, identity="local-fixture"):
        return ConfigRolloutStore(self.root, self.config, identity,
            lambda: dependency_signature(self.boot, self.inventory), clock=lambda: self.clock[0])

    def history(self):
        with closing(sqlite3.connect(self.path)) as con:
            return tuple(con.execute("SELECT * FROM master_proxy_config_revision ORDER BY profile,revision")), tuple(
                con.execute("SELECT * FROM master_proxy_config_active ORDER BY profile"))

    def unchanged(self, history, snapshot):
        self.assertEqual(self.history(), history)
        self.assertEqual(self.open_fixture().snapshot(), snapshot)

    def test_023_preview_and_changed_dependency_leave_history_intact(self):
        history, before = self.history(), self.store.snapshot()
        preview = self.store.preview({KEYS[0]:1000}, expected_revision=1)
        self.assertFalse(preview.report()["activation_performed"])
        self.assertFalse(preview.report()["host_compatibility_verified"])
        self.assertEqual(self.history(), history)
        self.inventory["components"][1]["health"] = "unhealthy"
        with self.assertRaisesRegex(RolloutConflict, "dependency_changed"):
            self.store.activate(preview)
        self.unchanged(history, before)

    def test_023_incompatible_input_missing_dependency_and_stale_preview_no_write(self):
        history, before = self.history(), self.store.snapshot()
        for patch in ({KEYS[0]:self.config.values[KEYS[0]]+1}, {KEYS[0]:True}, {"unrelated":1}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.store.preview(patch, expected_revision=1)
        self.boot["local_mutation_boot_gate_open"] = False
        with self.assertRaisesRegex(RolloutConflict, "dependencies_unverified"):
            self.store.preview({KEYS[0]:1000}, expected_revision=1)
        self.boot["local_mutation_boot_gate_open"] = True
        preview = self.store.preview({KEYS[0]:1000}, expected_revision=1)
        self.clock[0] = 31.0
        with self.assertRaisesRegex(RolloutConflict, "expired"):
            self.store.activate(preview)
        self.unchanged(history, before)

    def test_023_restart_and_backward_clock_cannot_apply_old_preview(self):
        history, before = self.history(), self.store.snapshot()
        preview = self.store.preview({KEYS[0]:1000}, expected_revision=1)
        with self.assertRaisesRegex(RolloutConflict, "startup_changed"):
            self.open_fixture("new-fixture-start").activate(preview)
        self.clock[0] = -1
        with self.assertRaisesRegex(RolloutConflict, "expired"):
            self.store.activate(preview)
        self.unchanged(history, before)

    def test_024_stale_rollback_cannot_overwrite_newer_revision(self):
        first = self.store.preview({KEYS[0]:1000}, expected_revision=1)
        self.store.activate(first)
        rollback = self.store.preview_rollback(expected_revision=2, target_revision=1)
        other = self.open_fixture()
        winning = other.activate(other.preview({KEYS[0]:2000},expected_revision=2))
        self.assertEqual(winning["revision"],3)
        history, before = self.history(), other.snapshot()
        with self.assertRaisesRegex(RolloutConflict, "revision_changed"):
            self.store.activate(rollback)
        self.unchanged(history,before)
        self.assertIsNone(before["last_host_verified_revision"])

    def test_024_atomic_pointer_failure_preserves_exact_prior_snapshot(self):
        first = self.store.activate(self.store.preview({KEYS[0]:1000},expected_revision=1))
        self.assertEqual(first["revision"],2)
        history, before = self.history(),self.store.snapshot()
        rollback = self.store.preview_rollback(expected_revision=2,target_revision=1)
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("CREATE TRIGGER fixture_abort BEFORE UPDATE ON master_proxy_config_active "
                        "BEGIN SELECT RAISE(ABORT, 'fixture'); END")
        with self.assertRaises(sqlite3.Error):
            self.store.activate(rollback)
        self.unchanged(history,before)

    def test_024_source_wiring_diagnostic_and_envelope_consumption_only(self):
        entry = ast.parse((ROOT/"services/system/msc_master_entrypoint.py").read_text())
        self.assertTrue(any(isinstance(n,ast.Call) and ast.unparse(n.func)=="ConfigRolloutStore"
                            for n in ast.walk(entry)))
        master = ast.parse((ROOT/"server.py").read_text())
        branch = next(n for n in ast.walk(master) if isinstance(n,ast.If) and ast.unparse(n.test)=="u.path == ROLLOUT_PATH")
        self.assertTrue(any(isinstance(n,ast.Call) and ast.unparse(n.func)=="rollout.snapshot"
                            for n in ast.walk(branch)))
        integrated = ast.parse((ROOT/"server_integrated.py").read_text())
        for name in ("_proxy", "_proxy_stream_upload"):
            fn = next(n for n in ast.walk(integrated) if isinstance(n,ast.FunctionDef) and n.name==name)
            self.assertEqual(sum(isinstance(n,ast.Call) and ast.unparse(n.func)=="self._proxy_resource_limits"
                                 for n in ast.walk(fn)),1)
        envelope = next(n for n in ast.walk(integrated) if isinstance(n,ast.FunctionDef) and n.name=="_proxy_resource_limits")
        self.assertTrue(any(isinstance(n,ast.Call) and ast.unparse(n.func)=="rollout.snapshot" for n in ast.walk(envelope)))


if __name__ == "__main__":
    unittest.main()
