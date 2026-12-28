"""PR37-033: independent model, transition faults, and concurrency invariants."""
import random
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path

from services.system.msc_master_lifecycle import LifecycleCoordinator


def persisted(path):
    with closing(sqlite3.connect(path)) as con:
        return (con.execute("SELECT * FROM master_lifecycle").fetchall(),
                con.execute("SELECT * FROM master_lifecycle_journal ORDER BY receipt_id").fetchall(),
                con.execute("SELECT * FROM sqlite_sequence ORDER BY name").fetchall())


class LifecycleInvariantTests(unittest.TestCase):
    def test_seeded_model_sequences(self):
        rng = random.Random(37033)
        for case in range(18):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "master.db"
                sqlite3.connect(path).close()
                life = LifecycleCoordinator(tmp, "server")
                stage, active = "booting", 0
                for _ in range(80):
                    op = rng.choice(("ready", "degraded", "admit", "release", "drain", "finish", "restart"))
                    before = persisted(path)
                    before_local = (life.stage, life.active, life.accepting)
                    valid = True
                    if op in ("ready", "degraded"):
                        call = lambda: life.start(op == "ready")
                        valid = stage == "booting"
                        if valid:
                            stage = "running" if op == "ready" else "degraded"
                    elif op == "admit":
                        allowed = stage in ("running", "degraded")
                        self.assertEqual(life.admit(), allowed)
                        active += int(allowed)
                        self.assertEqual(persisted(path), before)
                        call = None
                    elif op == "release":
                        call = life.release
                        valid = active > 0
                        if valid:
                            active -= 1
                    elif op == "drain":
                        call = life.begin_drain
                        valid = stage in ("booting", "running", "degraded")
                        if valid:
                            stage = "draining"
                    elif op == "finish":
                        worker = rng.choice((True, False))
                        call = lambda: life.finish(worker_stopped=worker, timeout=0)
                        valid = stage == "draining"
                        if valid:
                            stage = "stopped" if worker and active == 0 else "interrupted"
                    else:
                        # Restart models replacement after process exit, not live lease bypass.
                        life = LifecycleCoordinator(tmp, "server")
                        stage, active = "booting", 0
                        call = None
                    if call:
                        if valid:
                            call()
                        else:
                            with self.assertRaises(RuntimeError):
                                call()
                            self.assertEqual(persisted(path), before)
                            self.assertEqual((life.stage, life.active, life.accepting), before_local)
                    self.assertEqual((life.stage, life.active), (stage, active))
                    self.assertEqual(life.accepting, stage in ("running", "degraded"))
                    singleton, journal, _ = persisted(path)
                    self.assertEqual(singleton[0][1:4], (life.generation, "server", stage))
                    self.assertEqual(journal[-1][1:4], (life.generation, "server", stage))
                    self.assertEqual(len({(row[1], row[3]) for row in journal}), len(journal))

    def test_invalid_evidence_never_writes_or_changes_admission(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            sqlite3.connect(path).close()
            life = LifecycleCoordinator(tmp, "server")
            for call in (lambda: life.start("yes"),
                         lambda: life.start(True, reason="local_store_check_timeout"),
                         lambda: life.start(False, reason="local_schema_access_verified"),
                         lambda: life.begin_drain(fault="untrusted")):
                before = persisted(path)
                with self.assertRaises(ValueError):
                    call()
                self.assertEqual(persisted(path), before)
                self.assertEqual(life.stage, "booting")
            life.start(True)
            life.begin_drain(fault="serve_failed")
            for timeout in (-1, float("nan"), float("inf"), True, 31, "1"):
                before = persisted(path)
                with self.assertRaises(ValueError):
                    life.finish(worker_stopped=True, timeout=timeout)
                self.assertEqual(persisted(path), before)
            with self.assertRaises(ValueError):
                life.finish(worker_stopped=1, timeout=0)
            life.finish(worker_stopped=True, timeout=0)
            self.assertEqual(life.stage, "interrupted")
            self.assertEqual(life.snapshot()["timeline"]["receipts"][0]["reason"], "serve_failed")

    def test_failed_drain_holds_admission_and_retry_is_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            sqlite3.connect(path).close()
            life = LifecycleCoordinator(tmp, "server")
            life.start(True)
            with closing(sqlite3.connect(path)) as con, con:
                con.execute("CREATE TRIGGER reject_drain BEFORE INSERT ON master_lifecycle_journal WHEN NEW.stage='draining' BEGIN SELECT RAISE(ABORT,'fault'); END")
            before = persisted(path)
            with self.assertRaises(sqlite3.IntegrityError):
                life.begin_drain()
            self.assertEqual(persisted(path), before)
            self.assertEqual(life.stage, "running")
            self.assertFalse(life.admit())
            self.assertTrue(life.snapshot()["admission_held"])
            with closing(sqlite3.connect(path)) as con, con:
                con.execute("DROP TRIGGER reject_drain")
            life.begin_drain()
            life.finish(worker_stopped=True, timeout=0)
            self.assertEqual(life.stage, "stopped")
            self.assertFalse(life.snapshot()["admission_held"])

    def test_concurrent_finish_single_terminal_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            sqlite3.connect(path).close()
            life = LifecycleCoordinator(tmp, "server")
            life.start(True)
            self.assertTrue(life.admit())
            life.begin_drain()
            barrier = threading.Barrier(3)
            outcomes = []
            def finish():
                barrier.wait(timeout=3)
                try:
                    life.finish(worker_stopped=True, timeout=2)
                    outcomes.append("committed")
                except RuntimeError as exc:
                    outcomes.append(str(exc))
            workers = [threading.Thread(target=finish, daemon=True) for _ in range(2)]
            for worker in workers:
                worker.start()
            barrier.wait(timeout=3)
            life.release()
            for worker in workers:
                worker.join(timeout=4)
                self.assertFalse(worker.is_alive())
            self.assertCountEqual(outcomes, ["committed", "lifecycle_not_draining"])
            self.assertEqual(life.stage, "stopped")
            rows = persisted(path)[1]
            self.assertEqual(sum(row[3] in ("stopped", "interrupted") for row in rows), 1)

    def test_invalid_persisted_state_does_not_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            sqlite3.connect(path).close()
            life = LifecycleCoordinator(tmp, "server")
            life.begin_drain()
            life.finish(worker_stopped=True, timeout=0)
            for column, value in (("stage", "unknown"), ("generation", 0),
                                  ("generation", 2**63 - 1), ("entrypoint", "foreign"),
                                  ("recovered_stage", "stopped")):
                with self.subTest(column=column, value=value):
                    with closing(sqlite3.connect(path)) as con, con:
                        con.execute("UPDATE master_lifecycle SET generation=1,entrypoint='server',stage='stopped',recovered_stage=NULL")
                        con.execute("UPDATE master_lifecycle SET " + column + "=?", (value,))
                    before = persisted(path)
                    with self.assertRaisesRegex(RuntimeError, "invalid_persisted_lifecycle_state"):
                        LifecycleCoordinator(tmp, "server")
                    self.assertEqual(persisted(path), before)

    def test_stale_generation_cannot_commit_drain(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            sqlite3.connect(path).close()
            old = LifecycleCoordinator(tmp, "server")
            old.start(True)
            current = LifecycleCoordinator(tmp, "server")
            current.start(True)
            before = persisted(path)
            with self.assertRaisesRegex(RuntimeError, "stale_lifecycle_generation"):
                old.begin_drain()
            self.assertEqual(persisted(path), before)
            self.assertFalse(old.admit())
            self.assertTrue(current.admit())
            current.release()
