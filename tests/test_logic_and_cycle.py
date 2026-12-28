import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_memory_fabric import MemoryFabricStore
from services.fabric.msc_world_model import WorldModelStore


class LogicAndCycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.logic = LogicRuleStore(root / "logic.sqlite3")
        self.memory = MemoryFabricStore(root / "memory.sqlite3", self.fabric)
        self.world = WorldModelStore(root / "world.sqlite3", self.fabric, self.memory)
        self.cycles = CognitiveCycleEngine(root / "cycles.sqlite3", self.fabric, self.logic, self.memory, self.world)

    def tearDown(self):
        self.tmp.cleanup()

    def test_expanded_graph_has_specialty_fabrics(self):
        state = self.fabric.snapshot()
        ids = {node["fabric_id"] for node in state["nodes"]}
        self.assertGreaterEqual(state["totals"]["fabrics"], 40)
        for required in {"retrieval", "procedural_memory", "relational_memory", "memory_decay", "world_model", "prediction", "causal_reasoning", "uncertainty", "reward", "consolidation", "language", "resource_management"}:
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
        self.memory.encode(
            kind="procedural",
            subject="Safe deployment procedure",
            content="Safe deployment procedure: validate configuration, health check, preserve rollback, then request approval.",
            tags=["deployment", "approval", "health", "rollback"],
            importance=0.9,
            confidence=0.95,
        )
        self.world.observe(kind="service", name="deployment runtime", state={"healthy": True, "rollback": True}, confidence=0.95, salience=0.9)
        result = self.cycles.run(
            goal="Prepare a safe deployment candidate",
            observations={"risk_level": "high", "health_check": "required"},
            constraints=["Do not bypass owner approval"],
        )["cycle"]
        phases = [x["phase"] for x in result["trace"]]
        self.assertIn("perception", phases)
        self.assertIn("recall", phases)
        self.assertIn("world_context", phases)
        self.assertIn("logic", phases)
        self.assertIn("safety", phases)
        self.assertIn("learning", phases)
        self.assertGreaterEqual(result["memory_recall"]["count"], 1)
        self.assertTrue(any(item["kind"] == "procedural" for item in result["memory_recall"]["items"]))
        self.assertGreaterEqual(len(result["world_context"]["relevant_entities"]), 1)
        self.assertTrue(result["world_context"]["read_only"])
        self.assertFalse(result["world_state_mutated"])
        self.assertFalse(result["action"]["may_execute"])
        self.assertFalse(result["action"]["external_execution_performed"])
        self.assertTrue(result["action"]["requires_human_approval"])

    def test_cycle_world_context_is_read_only(self):
        entity = self.world.observe(kind="service", name="api", state={"online": True, "queue": 2}, confidence=0.9)["entity"]
        before = next(x for x in self.world.state()["entities"] if x["entity_id"] == entity["entity_id"])
        result = self.cycles.run(goal="Assess api queue", observations={"queue": 999})["cycle"]
        after = next(x for x in self.world.state()["entities"] if x["entity_id"] == entity["entity_id"])
        self.assertEqual(before["state"], after["state"])
        self.assertFalse(result["world_state_mutated"])
        self.assertEqual(result["world_context"]["summary"]["entities"], 1)

    def test_world_prediction_error_calibrates_cycle_confidence(self):
        self.memory.encode(kind="semantic", subject="queue planning", content="queue planning evidence", tags=["queue", "planning"], confidence=0.9, importance=0.8)
        baseline = self.cycles.run(goal="queue planning")['cycle']["confidence"]
        prediction = self.world.predict(subject="queue stays empty", expected={"queue": 0}, confidence=0.8)["prediction"]
        self.world.resolve_prediction(prediction_id=prediction["prediction_id"], observed={"queue": 10})
        calibrated = self.cycles.run(goal="queue planning")['cycle']
        self.assertGreaterEqual(calibrated["world_context"]["summary"]["average_prediction_error"], 0.9)
        self.assertLessEqual(calibrated["confidence"], baseline)
        self.assertTrue(any("prediction error" in risk.lower() for risk in calibrated["risks"]))

    def test_feedback_creates_durable_learning_in_both_memory_layers(self):
        cycle = self.cycles.run(goal="Remember a successful test", observations={"risk_level": "low"})["cycle"]
        before_legacy = self.fabric.snapshot()["totals"]["memories"]
        before_v2 = self.memory.state()["summary"]["active"]
        feedback = self.cycles.feedback(cycle_id=cycle["cycle_id"], outcome="All tests passed", score=0.9, notes="Keep this validation pattern.")
        after_legacy = self.fabric.snapshot()["totals"]["memories"]
        after_v2 = self.memory.state()["summary"]["active"]
        self.assertTrue(feedback["ok"])
        self.assertEqual(after_legacy, before_legacy + 1)
        self.assertEqual(after_v2, before_v2 + 1)
        self.assertIsNotNone(feedback["memory_v2_id"])
        episode = self.memory.get(feedback["memory_v2_id"])
        self.assertEqual(episode["kind"], "episodic")
        self.assertEqual(episode["source_ref"], cycle["cycle_id"])

    def test_feedback_changes_future_recall(self):
        first = self.cycles.run(goal="Improve update validation", observations={"risk_level": "low"})["cycle"]
        feedback = self.cycles.feedback(
            cycle_id=first["cycle_id"],
            outcome="Update validation passed with rollback verified",
            score=1.0,
            notes="Preserve rollback verification in future update planning.",
        )
        second = self.cycles.run(goal="Plan update validation with rollback", observations={"risk_level": "low"})["cycle"]
        ids = {item["memory_id"] for item in second["memory_recall"]["items"]}
        self.assertIn(feedback["memory_v2_id"], ids)


if __name__ == "__main__":
    unittest.main()
