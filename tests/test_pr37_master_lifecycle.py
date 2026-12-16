import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.system.msc_master_lifecycle import LifecycleCoordinator


class LifecycleTests(unittest.TestCase):
    def test_interrupted_boot_and_generation_fence(self):
        with tempfile.TemporaryDirectory() as tmp:
            sqlite3.connect(Path(tmp) / "master.db").close()
            first = LifecycleCoordinator(tmp, "server")
            second = LifecycleCoordinator(tmp, "server")
            self.assertEqual(second.snapshot()["generation"], 2)
            self.assertEqual(second.snapshot()["recovered_stage"], "booting")
            with self.assertRaisesRegex(RuntimeError, "stale_lifecycle_generation"):
                first.start(True)
            second.start(True)
            self.assertTrue(second.admit())
            second.begin_drain()
            self.assertFalse(second.admit())
            second.finish(worker_stopped=True, timeout=0)
            self.assertEqual(second.snapshot()["stage"], "interrupted")
            second.release()
            third = LifecycleCoordinator(tmp, "server")
            self.assertEqual(third.snapshot()["recovered_stage"], "interrupted")
            third.start(False)
            third.begin_drain()
            third.finish(worker_stopped=True)
            self.assertEqual(third.snapshot()["stage"], "stopped")
            fourth = LifecycleCoordinator(tmp, "server")
            self.assertIsNone(fourth.snapshot()["recovered_stage"])

    def test_monitor_timeout_records_interruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            sqlite3.connect(Path(tmp) / "master.db").close()
            lifecycle = LifecycleCoordinator(tmp, "server")
            lifecycle.start(True)
            with self.assertRaises(RuntimeError):
                lifecycle.start(True)
            lifecycle.begin_drain()
            lifecycle.finish(worker_stopped=False)
            self.assertEqual(lifecycle.snapshot()["stage"], "interrupted")
