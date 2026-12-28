import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch
from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.system.msc_master_runtime_context import contextual,current_context

class WorkingMemoryIsolationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=AttentionFabricStore(Path(tmp.name)/"attention.sqlite3")

    def test_concurrent_same_goal_no_cross_read_or_overwrite(self):
        barrier=Barrier(2)
        @contextual("cycle")
        def run(marker):
            slot="run:"+current_context().run_id
            row=self.store.focus_run(cycle_id=marker,goal="same goal",observations={"marker":marker},constraints=[marker],confidence=.5)
            barrier.wait(timeout=5)
            self.assertEqual(self.store.session(slot=slot)["observations"],{"marker":marker})
            with self.assertRaises(ValueError):
                self.store.focus_run(cycle_id=marker,goal="overwrite",observations={},constraints=[],confidence=.5)
            return row
        with ThreadPoolExecutor(max_workers=2) as pool:
            one,two=pool.map(run,["one","two"])
        self.assertNotEqual(one["session_id"],two["session_id"])
        @contextual("cycle")
        def foreign_read():
            with self.assertRaises(PermissionError):
                self.store.session(slot=one["slot"])
        foreign_read()
        self.assertNotIn("marker",repr(self.store.state()))

    def test_expired_run_cannot_read_or_receive_feedback(self):
        @contextual("cycle")
        def run():
            row=self.store.focus_run(cycle_id="one",goal="same",observations={},constraints=[],confidence=.5)
            with self.store._connect() as con:
                con.execute("UPDATE attention_sessions SET created_at='2000-01-01T00:00:00+00:00'")
            self.assertIsNone(self.store.session(slot=row["slot"]))
            return current_context().run_id
        parent=run()
        @contextual("feedback")
        def feedback():
            self.assertIsNone(self.store.record_run_outcome(cycle_id="one",parent_run_id=parent,outcome="old",score=1))
        feedback()

    def test_legacy_feedback_requires_exact_cycle(self):
        self.store.focus_cycle(cycle_id="new",goal="fixture",observations={},constraints=[],confidence=.5)
        self.assertIsNone(self.store.record_outcome(cycle_id="old",outcome="wrong",score=1))
        self.assertIsNone(self.store.session()["outcome"])
