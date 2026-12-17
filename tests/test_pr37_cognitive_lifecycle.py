import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_cognitive_runtime import CognitiveRuntimeCoordinator
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.fabric.msc_cognitive_lifecycle import StageJournal

class CognitiveLifecycleTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.engine=CognitiveCycleEngine(root/"cycles.sqlite3",ExpandedCognitiveFabricStore(root/"fabric.sqlite3"),LogicRuleStore(root/"logic.sqlite3"))
        self.runtime=CognitiveRuntimeCoordinator(self.engine,AttentionFabricStore(root/"attention.sqlite3",self.engine.fabric))

    def test_inference_interrupt(self):
        with patch.object(self.engine.fabric,"reason",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.engine.run(goal="fixture")
        state=self.engine.state()
        self.assertEqual(state["summary"]["cycles"],0)
        self.assertEqual(state["cognitive_stage_receipts"][0]["status"],"incomplete")

    def test_verifier_interrupt(self):
        with patch("services.fabric.msc_cognitive_cycle.verify_candidate",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.engine.run(goal="fixture")
        self.assertEqual(self.engine.state()["summary"]["cycles"],0)
        with self.engine._connect() as con:
            self.assertEqual([r[0] for r in con.execute("SELECT stage FROM cognitive_stage_receipts ORDER BY stage_no")],
                             ["context","inference","verification","failed"])

    def test_executive_failure(self):
        with patch.object(self.runtime.attention_store,"focus_cycle",side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.runtime.run(goal="fixture")
        row=self.engine.recent()[0]
        self.assertEqual(row["cognitive_lifecycle"]["core"]["status"],"candidate_complete")
        self.assertEqual(row["cognitive_lifecycle"]["executive"]["status"],"incomplete")
        self.assertFalse(row["final_conclusion_verified"])
        with self.assertRaisesRegex(ValueError,"cognitive_cycle_incomplete"):
            self.engine.feedback(cycle_id=row["cycle_id"],outcome="fixture",score=1.0)
        self.assertEqual(self.engine.state()["summary"]["feedback"],0)

    def test_success_and_illegal_transition(self):
        cycle=self.runtime.run(goal="fixture")["cycle"]
        self.assertEqual(cycle["executive_lifecycle"]["status"],"candidate_complete")
        self.assertFalse(cycle["executive_lifecycle"]["final_conclusion_verified"])
        j=StageJournal(self.engine._connect,"fixture","core")
        j.advance("context")
        with self.assertRaises(ValueError):
            j.advance("disposition")
        j.fail()
        with self.assertRaises(ValueError):
            j.advance("inference")
