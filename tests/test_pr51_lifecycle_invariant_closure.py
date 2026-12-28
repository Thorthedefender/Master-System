"""PR37-033: local persisted state invariants, without live process or worker."""
import ast
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_master_lifecycle import LifecycleCoordinator
from test_pr37_master_lifecycle_invariants import persisted

ROOT = Path(__file__).resolve().parents[1]


class LifecycleClosureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/"master.db"
        sqlite3.connect(self.path).close()

    def test_both_terminal_states_reject_all_transition_requests_without_writes(self):
        for worker, expected in ((True,"stopped"),(False,"interrupted")):
            life = LifecycleCoordinator(self.tmp.name,"server")
            life.begin_drain()
            life.finish(worker_stopped=worker,timeout=0)
            self.assertEqual(life.stage,expected)
            before = persisted(self.path)
            for call in (lambda: life.start(True),lambda: life.start(False),
                         life.begin_drain,lambda: life.finish(worker_stopped=True,timeout=0)):
                with self.assertRaises(RuntimeError):
                    call()
                self.assertFalse(life.admit())
                self.assertEqual(persisted(self.path),before)
                self.assertEqual(life.stage,expected)

    def test_failed_ready_receipt_preserves_boot_state(self):
        life = LifecycleCoordinator(self.tmp.name,"server")
        with closing(sqlite3.connect(self.path)) as con,con:
            con.execute("CREATE TRIGGER fail_ready BEFORE INSERT ON master_lifecycle_journal "
                        "WHEN NEW.stage='running' BEGIN SELECT RAISE(ABORT,'fixture'); END")
        before = persisted(self.path)
        with self.assertRaises(sqlite3.Error):
            life.start(True)
        self.assertEqual(persisted(self.path),before)
        self.assertEqual(life.stage,"booting")
        self.assertFalse(life.admit())

    def test_failed_terminal_receipt_preserves_drain_and_prior_fault(self):
        life = LifecycleCoordinator(self.tmp.name,"server")
        life.start(False)
        life.begin_drain(fault="serve_failed")
        with closing(sqlite3.connect(self.path)) as con,con:
            con.execute("CREATE TRIGGER fail_finish BEFORE INSERT ON master_lifecycle_journal "
                        "WHEN NEW.stage='interrupted' BEGIN SELECT RAISE(ABORT,'fixture'); END")
        before = persisted(self.path)
        with self.assertRaises(sqlite3.Error):
            life.finish(worker_stopped=True,timeout=0)
        self.assertEqual(persisted(self.path),before)
        self.assertEqual(life.stage,"draining")
        self.assertFalse(life.admit())
        with closing(sqlite3.connect(self.path)) as con,con:
            con.execute("DROP TRIGGER fail_finish")
        life.finish(worker_stopped=True,timeout=0)
        self.assertEqual(life.stage,"interrupted")
        self.assertEqual(life.snapshot()["timeline"]["receipts"][0]["reason"],"serve_failed")

    def test_stale_terminal_attempt_preserves_current_generation(self):
        old = LifecycleCoordinator(self.tmp.name,"server")
        old.begin_drain()
        current = LifecycleCoordinator(self.tmp.name,"server")
        before = persisted(self.path)
        with self.assertRaisesRegex(RuntimeError,"stale_lifecycle_generation"):
            old.finish(worker_stopped=True,timeout=0)
        self.assertEqual(persisted(self.path),before)
        self.assertEqual(current.stage,"booting")
        self.assertFalse(current.admit())
        self.assertFalse(old.admit())

    def test_source_shared_lifecycle_wiring_only(self):
        tree = ast.parse((ROOT/"services/system/msc_master_entrypoint.py").read_text())
        calls = {ast.unparse(n.func) for n in ast.walk(tree) if isinstance(n,ast.Call)}
        self.assertIn("LifecycleCoordinator",calls)
        for name in ("lifecycle.start","lifecycle.begin_drain","lifecycle.finish"):
            self.assertIn(name,calls)
        for file in ("server.py","server_integrated.py","server_attention_integrated.py","server_runtime.py"):
            src = ast.parse((ROOT/file).read_text())
            self.assertTrue(any(isinstance(n,ast.Call) and ast.unparse(n.func)=="serve_master"
                                for n in ast.walk(src)))


if __name__=="__main__":
    unittest.main()
