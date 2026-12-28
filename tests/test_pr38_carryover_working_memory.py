import tempfile
import unittest
from pathlib import Path
from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.system.msc_master_runtime_context import contextual,current_context

class WorkingContextEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=AttentionFabricStore(Path(tmp.name)/"attention.db")
    def test_missing_cycle_reference_does_not_create_run_slot(self):
        @contextual("cycle")
        def run():
            with self.assertRaises(ValueError):
                self.store.focus_run(cycle_id="",goal="fixture",observations={},constraints=[],confidence=.5)
            self.assertIsNone(self.store.session(slot="run:"+current_context().run_id))
        run()
    def test_invalid_parent_reference_and_naive_time_hold(self):
        @contextual("cycle")
        def run():
            row=self.store.focus_run(cycle_id="fixture-cycle",goal="fixture",observations={},constraints=[],confidence=.5)
            parent=current_context().run_id
            with self.store._connect() as c:
                c.execute("UPDATE attention_sessions SET created_at='2027-01-01T00:00:00' WHERE session_id=?",(row["session_id"],))
            self.assertIsNone(self.store.session(slot=row["slot"]))
            return parent
        parent=run()
        @contextual("feedback")
        def feedback():
            for ref in (None,"invalid",parent):
                self.assertIsNone(self.store.record_run_outcome(cycle_id="fixture-cycle",parent_run_id=ref,outcome="synthetic",score=0))
        feedback()
        with self.store._connect() as c:
            self.assertIsNone(c.execute("SELECT outcome_json FROM attention_sessions").fetchone()[0])
