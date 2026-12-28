import threading
import time
import unittest
from unittest.mock import patch
from services.system import msc_master_entrypoint as entry

class Handler:
    runtime_entrypoint="server_runtime"

class EntryCleanupTests(unittest.TestCase):
    def exercise(self,fail_at):
        stop_seen=threading.Event()
        monitor_started=threading.Event()
        server_closed=[]
        calls=[]
        class FakeServer:
            def __init__(self,*_):pass
            def __enter__(self):return self
            def __exit__(self,*_):server_closed.append(True)
            def serve_forever(self):
                if not monitor_started.wait(.5):raise AssertionError("fixture monitor not started")
        class Ready:
            def __init__(self,*_):pass
            def start(self):pass
            def allows_local_mutation(self):return True
            def snapshot(self):return {"reason":"fixture"}
            def stop(self):
                calls.append("stop_readiness")
                if fail_at=="readiness":raise RuntimeError("fixture readiness stop")
        class Lifecycle:
            stage="running"
            def __init__(self,*_):pass
            def start(self,*_,**__):pass
            def begin_drain(self,*,fault=None):
                calls.append(("drain",fault))
                if fail_at=="drain":raise RuntimeError("fixture drain receipt")
                self.stage="draining"
            def finish(self,*,worker_stopped,fault=None):
                self.stage="interrupted" if fault else "stopped"
                calls.append(("finish",worker_stopped,fault))
        def monitor(stop):
            monitor_started.set()
            if stop.wait(1):
                # Worker must be joined even when shutdown evidence fails.
                time.sleep(.02)
                stop_seen.set()
        with patch.object(entry,"BootReadiness",Ready),patch.object(entry,"LifecycleCoordinator",Lifecycle),patch.object(entry,"startup_snapshot",return_value=(None,None)):
            with self.assertRaises(RuntimeError):
                entry.serve_master("fixture",0,Handler,server_factory=FakeServer,
                                   monitor=monitor,state_dir="synthetic-not-read")
        return stop_seen,server_closed,calls
    def test_readiness_stop_failure_still_joins_and_records_interruption(self):
        stopped,closed,calls=self.exercise("readiness")
        self.assertTrue(stopped.is_set())
        self.assertEqual(closed,[True])
        self.assertIn(("drain","shutdown_failed"),calls)
        self.assertIn(("finish",True,"shutdown_failed"),calls)
    def test_drain_failure_still_joins_worker_and_does_not_claim_finish(self):
        stopped,closed,calls=self.exercise("drain")
        self.assertTrue(stopped.is_set())
        self.assertEqual(closed,[True])
        self.assertFalse(any(isinstance(x,tuple) and x[0]=="finish" for x in calls))
