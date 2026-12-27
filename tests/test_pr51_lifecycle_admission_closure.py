"""PR37-010: local generation admission fence, no managed process or worker."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from services.system.msc_master_lifecycle import LifecycleCoordinator
from test_pr37_master_lifecycle_invariants import persisted


class LifecycleAdmissionClosureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "master.db"
        sqlite3.connect(self.path).close()

    def test_replaced_running_generation_cannot_admit(self):
        prior = LifecycleCoordinator(self.tmp.name, "server")
        prior.start(True)
        self.assertTrue(prior.admit())
        replacement = LifecycleCoordinator(self.tmp.name, "server")
        self.assertEqual(replacement.recovered_stage, "running")
        before = persisted(self.path)
        self.assertFalse(prior.admit())
        self.assertEqual(prior.active, 1)
        self.assertTrue(prior.snapshot()["admission_held"])
        prior.release()
        self.assertEqual(persisted(self.path), before)
        replacement.start(True)
        self.assertTrue(replacement.admit())
        replacement.release()

    def test_replaced_degraded_generation_cannot_admit(self):
        prior = LifecycleCoordinator(self.tmp.name, "server")
        prior.start(False)
        replacement = LifecycleCoordinator(self.tmp.name, "server")
        self.assertEqual(replacement.recovered_stage, "degraded")
        before = persisted(self.path)
        self.assertFalse(prior.admit())
        self.assertTrue(prior.snapshot()["admission_held"])
        self.assertEqual(persisted(self.path), before)

    def test_missing_database_holds_without_creating_store(self):
        life = LifecycleCoordinator(self.tmp.name, "server")
        life.start(True)
        self.path.rename(self.path.with_suffix(".retained"))
        self.assertFalse(life.admit())
        self.assertFalse(self.path.exists())
        self.assertTrue(life.snapshot()["admission_held"])

    def test_invalid_singleton_or_stage_holds_without_mutation(self):
        for sql in (
            "DELETE FROM master_lifecycle",
            "UPDATE master_lifecycle SET stage='draining'",
            "UPDATE master_lifecycle SET entrypoint='server_runtime'",
            "UPDATE master_lifecycle SET recovered_stage='running'",
        ):
            life = LifecycleCoordinator(self.tmp.name, "server")
            life.start(True)
            with closing(sqlite3.connect(self.path)) as con,con:
                con.execute(sql)
            before=persisted(self.path)
            self.assertFalse(life.admit())
            self.assertEqual(life.active,0)
            self.assertEqual(persisted(self.path),before)
            # Reset the disposable singleton only for the next isolated case.
            with closing(sqlite3.connect(self.path)) as con,con:
                con.execute("DELETE FROM master_lifecycle")
            # Receipt history is retained, so the next case needs a fresh DB.
            self.path.unlink()
            sqlite3.connect(self.path).close()

    def test_exclusive_database_lock_holds_without_new_request(self):
        life = LifecycleCoordinator(self.tmp.name, "server")
        life.start(True)
        before=persisted(self.path)
        with closing(sqlite3.connect(self.path)) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            self.assertFalse(life.admit())
            self.assertEqual(life.active,0)
            lock.rollback()
        self.assertTrue(life.snapshot()["admission_held"])
        self.assertEqual(persisted(self.path),before)

    def test_admission_release_and_drain_serialize_locally(self):
        life = LifecycleCoordinator(self.tmp.name,"server")
        life.start(True)
        barrier=threading.Barrier(3)
        admitted=[]
        def request():
            barrier.wait(timeout=2)
            accepted=life.admit()
            admitted.append(accepted)
            if accepted:
                life.release()
        workers=[threading.Thread(target=request,daemon=True) for _ in range(2)]
        for worker in workers:
            worker.start()
        barrier.wait(timeout=2)
        life.begin_drain()
        for worker in workers:
            worker.join(timeout=3)
            self.assertFalse(worker.is_alive())
        self.assertEqual(life.active,0)
        self.assertEqual(len(admitted),2)
        self.assertFalse(life.admit())
        life.finish(worker_stopped=True,timeout=0)
        self.assertEqual(life.stage,"stopped")
        self.assertEqual(sum(row[3]=="stopped" for row in persisted(self.path)[1]),1)
