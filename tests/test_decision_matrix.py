import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_cognitive_runtime import CognitiveRuntimeCoordinator
from services.fabric.msc_conflict_fabric import ConflictResolutionStore
from services.fabric.msc_curiosity_fabric import CuriosityFabricStore
from services.fabric.msc_decision_matrix import DecisionEvidenceStore
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_memory_fabric import MemoryFabricStore


class DecisionEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.decision = DecisionEvidenceStore(root / "decision.sqlite3", self.fabric)

    def tearDown(self):
        self.tmp.cleanup()

    def test_matrix_builds_multiple_candidates_when_uncertain(self):
        cycle = {
            "cycle_id": "cycle-uncertain",
            "goal": "Choose a safe next step",
            "confidence": 0.3,
            "candidate_plan": ["Keep the action behind owner review."],
            "memory_recall": {"count": 0},
            "world_context": {"relevant_entities": [], "summary": {"average_prediction_error": 0.2, "open_predictions": 0}},
            "logic": {"fired_rules": 0},
        }
        attention = {"unresolved": ["Need more evidence"]}
        curiosity = {"items": [{"status": "open", "question": "What evidence is missing?"}]}
        result = self.decision.build(cycle, attention=attention, curiosity=curiosity, conflicts={"conflicts": []})
        types = {x["candidate_type"] for x in result["candidates"]}
        self.assertIn("bounded_plan", types)
        self.assertIn("evidence_first", types)
        self.assertFalse(result["safety"]["review_score_is_authorization"])
        self.assertFalse(result["safety"]["external_execution"])

    def test_high_conflict_blocks_plan_escalation(self):
        cycle = {
            "cycle_id": "cycle-conflicted",
            "goal": "Review a risky operation",
            "confidence": 0.8,
            "candidate_plan": ["Request owner review."],
            "memory_recall": {"count": 3},
            "world_context": {"relevant_entities": [{"entity_id": "x"}], "summary": {"average_prediction_error": 0.05, "open_predictions": 0}},
            "logic": {"fired_rules": 2},
        }
        conflicts = {"conflicts": [{"status": "open", "severity": "high", "claim_key": "risk_level", "candidates": [{}, {}]}]}
        result = self.decision.build(cycle, attention={"unresolved": []}, curiosity={"items": []}, conflicts=conflicts)
        self.assertEqual(result["status"], "blocked_by_conflict")
        bounded = next(x for x in result["candidates"] if x["candidate_type"] == "bounded_plan")
        self.assertEqual(bounded["review_state"], "blocked")
        self.assertTrue(bounded["blockers"])
        self.assertIn("resolve_conflicts", {x["candidate_type"] for x in result["candidates"]})

    def test_runtime_emits_matrix_but_never_authorizes(self):
        root = Path(self.tmp.name)
        logic = LogicRuleStore(root / "logic.sqlite3")
        memory = MemoryFabricStore(root / "memory.sqlite3", self.fabric)
        cycles = CognitiveCycleEngine(root / "cycles.sqlite3", self.fabric, logic, memory)
        attention = AttentionFabricStore(root / "attention.sqlite3", self.fabric)
        curiosity = CuriosityFabricStore(root / "curiosity.sqlite3", self.fabric)
        conflicts = ConflictResolutionStore(root / "conflicts.sqlite3", self.fabric)
        runtime = CognitiveRuntimeCoordinator(cycles, attention, curiosity, conflicts, self.decision)
        result = runtime.run(goal="Plan an inspectable change", observations={"risk_level": "low"})
        self.assertIsNotNone(result["decision_matrix"])
        self.assertFalse(result["cycle"]["decision_score_is_authorization"])
        state = runtime.state()
        self.assertIn("decisions", state["summary"])
        self.assertFalse(state["safety"]["decision_matrix_can_execute"])
        self.assertFalse(state["safety"]["decision_matrix_can_self_approve"])

    def test_state_persists_candidate_metrics(self):
        cycle = {
            "cycle_id": "cycle-state",
            "goal": "Persist matrix",
            "confidence": 0.7,
            "candidate_plan": ["Review evidence."],
            "memory_recall": {"count": 2},
            "world_context": {"relevant_entities": [], "summary": {"average_prediction_error": 0.1, "open_predictions": 0}},
            "logic": {"fired_rules": 1},
        }
        built = self.decision.build(cycle, attention={"unresolved": []}, curiosity={"items": []}, conflicts={"conflicts": []})
        state = self.decision.state()
        self.assertEqual(state["recent"][0]["matrix_id"], built["matrix_id"])
        self.assertIn("evidence_strength", state["recent"][0]["candidates"][0]["metrics"])
        self.assertFalse(state["safety"]["review_score_is_authorization"])


if __name__ == "__main__":
    unittest.main()
