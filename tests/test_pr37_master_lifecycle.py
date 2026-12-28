import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.system.msc_master_lifecycle import LifecycleCoordinator, JOURNAL_LIMIT, TIMELINE_LIMIT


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

    def test_journal_retention_restart_and_duplicate_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            sqlite3.connect(path).close()
            for _ in range(JOURNAL_LIMIT // 4 + 2):
                lifecycle = LifecycleCoordinator(tmp, "server")
                lifecycle.start(True)
                with self.assertRaisesRegex(RuntimeError, "invalid_lifecycle_transition"):
                    lifecycle.start(True)
                lifecycle.begin_drain()
                lifecycle.finish(worker_stopped=True)
            timeline = lifecycle.snapshot()["timeline"]
            self.assertEqual(len(timeline["receipts"]), TIMELINE_LIMIT)
            self.assertTrue(timeline["more_retained"])
            self.assertEqual(timeline["receipts"][0]["reason"], "clean_shutdown")
            with sqlite3.connect(path) as con:
                count, distinct = con.execute("SELECT count(*), count(DISTINCT receipt_id) FROM master_lifecycle_journal").fetchone()
                self.assertEqual(count, JOURNAL_LIMIT)
                self.assertEqual(distinct, count)
                self.assertEqual(con.execute("SELECT count(*) FROM master_lifecycle_journal WHERE generation=? AND stage='running'", (lifecycle.generation,)).fetchone()[0], 1)

    def test_fault_receipt_survives_restart_and_legacy_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            with sqlite3.connect(path) as con:
                con.execute("CREATE TABLE master_lifecycle (singleton INTEGER PRIMARY KEY, generation INTEGER, entrypoint TEXT, stage TEXT, recovered_stage TEXT)")
                con.execute("INSERT INTO master_lifecycle VALUES(1,7,'server','running',NULL)")
            lifecycle = LifecycleCoordinator(tmp, "server")
            lifecycle.begin_drain(fault="bind_failed")
            lifecycle.finish(worker_stopped=True, fault="bind_failed")
            self.assertEqual(lifecycle.snapshot()["stage"], "interrupted")
            restarted = LifecycleCoordinator(tmp, "server")
            rows = restarted.snapshot()["timeline"]["receipts"]
            self.assertEqual([row["stage"] for row in rows], ["booting", "interrupted", "draining", "booting"])
            self.assertEqual(rows[0]["recovered_stage"], "interrupted")
            self.assertEqual(rows[1]["reason"], "bind_failed")
            self.assertEqual(rows[-1]["recovered_stage"], "running")
            self.assertEqual(rows[-1]["generation"], 8)

    def test_receipt_failure_rolls_back_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            sqlite3.connect(path).close()
            lifecycle = LifecycleCoordinator(tmp, "server")
            with sqlite3.connect(path) as con:
                con.execute("CREATE TRIGGER reject_receipt BEFORE INSERT ON master_lifecycle_journal WHEN NEW.stage='running' BEGIN SELECT RAISE(ABORT,'fault'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                lifecycle.start(True)
            self.assertEqual(lifecycle.snapshot()["stage"], "booting")
            self.assertFalse(lifecycle.admit())
            with sqlite3.connect(path) as con:
                self.assertEqual(con.execute("SELECT stage FROM master_lifecycle").fetchone()[0], "booting")
            lifecycle.begin_drain()
            lifecycle.finish(worker_stopped=True)

    def test_readiness_and_failed_drain_reasons(self):
        with tempfile.TemporaryDirectory() as tmp:
            sqlite3.connect(Path(tmp) / "master.db").close()
            lifecycle = LifecycleCoordinator(tmp, "server")
            lifecycle.start(False, reason="local_store_check_timeout")
            self.assertTrue(lifecycle.admit())
            lifecycle.begin_drain()
            lifecycle.finish(worker_stopped=False, timeout=0)
            rows = lifecycle.snapshot()["timeline"]["receipts"]
            self.assertEqual(rows[0]["reason"], "request_and_worker_timeout")
            self.assertEqual(rows[0]["active_requests"], 1)
            self.assertEqual(rows[2]["reason"], "local_store_check_timeout")
            lifecycle.release()

    def test_native_bootstrap_bind_and_serve_faults(self):
        from unittest.mock import patch
        from services.system.msc_master_entrypoint import serve_master

        class Handler:
            runtime_entrypoint = "server"

        class BrokenServer:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def serve_forever(self):
                raise RuntimeError("private fault detail")

        def bind_failure(*args):
            raise OSError("private bind detail")

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            sqlite3.connect(path).close()
            with self.assertRaises(OSError):
                serve_master("localhost", 0, Handler, state_dir=tmp, server_factory=bind_failure)
            with patch("services.system.msc_master_entrypoint.startup_snapshot", return_value=(None, None)):
                with self.assertRaises(RuntimeError):
                    serve_master("localhost", 0, Handler, state_dir=tmp,
                                 server_factory=lambda *args: BrokenServer())
            with sqlite3.connect(path) as con:
                rows = con.execute("SELECT stage,reason FROM master_lifecycle_journal ORDER BY receipt_id").fetchall()
            self.assertIn(("interrupted", "bind_failed"), rows)
            self.assertEqual(rows[-1], ("interrupted", "serve_failed"))
            self.assertNotIn("private", repr(rows))
