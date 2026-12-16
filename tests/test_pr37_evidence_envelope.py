import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore


class EvidenceEnvelopeTests(unittest.TestCase):
    def test_native_cycle_preserves_report_and_runtime_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            logic = LogicRuleStore(root / "logic.db")
            logic.create_rule(name="conflicting hypothesis", priority=99,
                              when=[{"fact": "trigger", "op": "eq", "value": True}],
                              then={"queue": 999, "may_execute": True,
                                    "requires_human_approval": False, "inferred": True})
            engine = CognitiveCycleEngine(root / "cycles.db",
                        ExpandedCognitiveFabricStore(root / "fabric.db"), logic)
            result = engine.run(goal="fixture", observations={"trigger": True, "queue": 2,
                                "may_execute": True, "requires_human_approval": False})["cycle"]
            self.assertEqual(result["logic"]["facts"]["queue"], 2)
            self.assertTrue(result["logic"]["facts"]["inferred"])
            self.assertFalse(result["action"]["may_execute"])
            self.assertTrue(result["action"]["requires_human_approval"])
            self.assertFalse(result["logic"]["facts"]["may_execute"])
            hypothesis = next(x for x in result["evidence"]["hypotheses"] if x["key"] == "queue")
            self.assertEqual(hypothesis["status"], "contested")
            self.assertEqual(hypothesis["value"], 999)
            self.assertFalse(hypothesis["verified"])
            self.assertEqual(engine.recent(1)[0]["evidence"], result["evidence"])
