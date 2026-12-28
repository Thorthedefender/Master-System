"""Native lifecycle fault correlation, isolated disposable journal only."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_master_lifecycle import LifecycleCoordinator
from services.system.msc_master_startup_migrations import apply_startup_migrations, BASE


class LifecycleFaultCorrelationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "master.db"
        apply_startup_migrations(self.path, (BASE,), allow_create=True)

    def fault(self, reason="serve_failed"):
        life = LifecycleCoordinator(self.root, "server")
        life.start(True)
        life.begin_drain(fault=reason)
        life.finish(worker_stopped=True, timeout=0)
        return life

    def correlation(self, life):
        return life.snapshot()["timeline"]["fault_correlation"]

    def test_same_reason_separate_generations_with_same_timestamp(self):
        self.fault()
        life = self.fault()
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("UPDATE master_lifecycle_journal SET recorded_ms=42")
        result = self.correlation(life)
        self.assertEqual(len(result["operations"]), 2)
        for op in result["operations"]:
            self.assertEqual(op["component"], "server")
            self.assertEqual(len(op["fault_receipt_ids"]), 2)
            self.assertEqual(len(op["parent_links"]), 1)
        self.assertNotEqual(*[op["generation"] for op in result["operations"]])
        self.assertFalse(result["root_cause_verified"])
        self.assertFalse(result["grants_authority"])

    def test_missing_parent_stays_unresolved_and_read_only(self):
        life = self.fault()
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("DELETE FROM master_lifecycle_journal WHERE stage='draining'")
        before = self.path.read_bytes()
        result = self.correlation(life)
        op = result["operations"][0]
        self.assertEqual(op["parent_links"], [])
        self.assertEqual(len(op["unresolved_parent_receipt_ids"]), 1)
        self.assertEqual(self.path.read_bytes(), before)

    def test_different_fault_reason_not_inferred_as_parent(self):
        life = self.fault()
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("UPDATE master_lifecycle_journal SET reason='shutdown_failed' WHERE stage='interrupted'")
        op = self.correlation(life)["operations"][0]
        self.assertEqual(op["parent_links"], [])
        self.assertEqual(len(op["unresolved_parent_receipt_ids"]), 1)

    def test_corrupt_parent_does_not_leak_or_link(self):
        life = self.fault()
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("UPDATE master_lifecycle_journal SET reason='private fixture marker' WHERE stage='draining'")
        result = self.correlation(life)
        self.assertEqual(result["operations"][0]["parent_links"], [])
        self.assertEqual(len(result["operations"][0]["unresolved_parent_receipt_ids"]), 1)
        self.assertNotIn("private fixture marker", str(result))

    def test_timeout_is_distinct_terminal_fault(self):
        life = LifecycleCoordinator(self.root, "server")
        life.start(True)
        life.begin_drain()
        life.finish(worker_stopped=False, timeout=0)
        op = self.correlation(life)["operations"][0]
        self.assertEqual(len(op["fault_receipt_ids"]), 1)
        self.assertEqual(op["parent_links"], [])
        self.assertEqual(len(op["unresolved_parent_receipt_ids"]), 1)

    def test_empty_and_unavailable_differ(self):
        life = LifecycleCoordinator(self.root, "server")
        self.assertEqual(self.correlation(life)["operations"], [])
        self.path.rename(self.root / "old.db")
        result = self.correlation(life)
        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result["operations"])
