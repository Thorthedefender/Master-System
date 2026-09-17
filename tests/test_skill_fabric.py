import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_memory_fabric import MemoryFabricStore
from services.fabric.msc_skill_fabric import SkillSelectionStore


class SkillSelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.memory = MemoryFabricStore(root / "memory.sqlite3", self.fabric)
        self.skills = SkillSelectionStore(root / "skills.sqlite3", self.memory, self.fabric)

    def tearDown(self):
        self.tmp.cleanup()

    def test_register_creates_structured_skill_and_procedural_memory(self):
        result = self.skills.register(
            name="Health-gated deployment",
            description="Prepare a deployment candidate with rollback and health validation.",
            steps=["Validate tests", "Prepare rollback", "Request owner approval"],
            tags=["deployment", "health", "rollback"],
            preconditions={"tests_green": True},
            effects={"deployment_ready": True},
            risk="medium",
            confidence=0.9,
        )
        skill = result["skill"]
        self.assertEqual(skill["name"], "Health-gated deployment")
        memory = self.memory.get(skill["memory_id"])
        self.assertEqual(memory["kind"], "procedural")
        self.assertIn("skill", memory["tags"])

    def test_match_respects_preconditions_and_never_invokes(self):
        self.skills.register(
            name="Safe deploy",
            description="Deploy only after tests pass.",
            steps=["Check tests", "Request approval"],
            tags=["deploy", "tests"],
            preconditions={"tests_green": True},
            confidence=0.9,
        )
        blocked = self.skills.match(query="deploy after tests", facts={"tests_green": False})
        self.assertFalse(blocked["matches"][0]["preconditions_satisfied"])
        self.assertTrue(blocked["matches"][0]["blockers"])
        self.assertFalse(blocked["matches"][0]["invocation_allowed"])
        ready = self.skills.match(query="deploy after tests", facts={"tests_green": True})
        self.assertTrue(ready["matches"][0]["preconditions_satisfied"])
        self.assertFalse(ready["safety"]["skill_invocation"])

    def test_outcome_updates_skill_history_and_creates_episode(self):
        skill = self.skills.register(
            name="Validate build",
            description="Run the bounded validation sequence.",
            steps=["Compile", "Test", "Build"],
            tags=["validation"],
        )["skill"]
        before = skill["success_score"]
        updated = self.skills.record_outcome(skill_id=skill["skill_id"], score=1.0, notes="All checks passed")["skill"]
        self.assertEqual(updated["use_count"], 1)
        self.assertGreater(updated["success_score"], before)
        recall = self.memory.recall(query="skill outcome validate build", kinds=["episodic"], touch=False)
        self.assertGreaterEqual(recall["count"], 1)


if __name__ == "__main__":
    unittest.main()
