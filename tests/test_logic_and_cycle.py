import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore


class LogicAndCycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.logic = LogicRuleStore(root / "logic.sqlite3")
        self.cycles = CognitiveCycleEngine(root / "cycles.sqlite3", self.fabric, self.logic)

    def tearDown(self):
        self.tmp.cleanup()

    def test_expanded_graph_has_specialty_fabrics(self):
        state = self.fabric.snapshot()
        ids = {node["fabric_id"] for node in state["nodes"]}
        self.assertGreaterEqual(state["totals"]["fabrics"], 40)
        for required in {"retrieval", "procedural_memory", "world_model", "prediction", "causal_reasoning", "uncertainty", "reward", "consolidation", "language", "resource_management"}:
            self.assertIn(required, ids)

    def test_builtin_logic_is_safe_and_forward_chains(self):
        result = self.logic.evaluate({"risk_level": "critical", "confidence": 0.2, "memory_matches": 0})
        self.assertTrue(result["facts"]["requires_human_approval"])
        self.assertFalse(result["facts"]["may_execute"])
        self.assertTrue(result["facts"]["needs_more_evidence"])
        self.assertGreaterEqual(result["fired_rules"], 2)
        self.assertFalse(result["external_execution"])

    def test_custom_rule_derives_fact_without_eval(self):
        created = self.logic.create_rule(
            name="Known person route",
            when=[{"fact": "person_known", "op": "eq", "value": True}],
            then={"route_person_store": True},
            priority=55,
        )
        self.assertTrue(created["ok"])
        result = self.logic.evaluate({"person_known": True})
        self.assertTrue(result["facts"]["route_person_store"])
        self.assertFalse(self.logic.state()["safety"]["eval_used"])

    def test_cycle_is_traceable_and_never_executes(self):
        self.fabric.learn(
            subject="Safe deployment",
            content="Deployment changes should remain approval gated and health checked.",
            tags=["deployment", "approval", "health"],
            importance=0.8,
        )
        result = self.cycles.run(
            goal="Prepare a safe deployment candidate",
            observations={"risk_level": "high", "health_check": "required"},
            constraints=["Do not bypass owner approval"],
        )["cycle"]
        phases = [x["phase"] for x in result["trace"]]
        self.assertIn("perception", phases)
        self.assertIn("logic", phases)
        self.assertIn("safety", phases)
        self.assertIn("learning", phases)
        self.assertFalse(result["action"]["may_execute"])
        self.assertFalse(result["action"]["external_execution_performed"])
        self.assertTrue(result["action"]["requires_human_approval"])

    def test_feedback_creates_durable_learning(self):
        cycle = self.cycles.run(goal="Remember a successful test", observations={"risk_level": "low"})["cycle"]
        before = self.fabric.snapshot()["totals"]["memories"]
        feedback = self.cycles.feedback(cycle_id=cycle["cycle_id"], outcome="All tests passed", score=0.9, notes="Keep this validation pattern.")
        after = self.fabric.snapshot()["totals"]["memories"]
        self.assertTrue(feedback["ok"])
        self.assertEqual(after, before + 1)


if __name__ == "__main__":
    unittest.main()
