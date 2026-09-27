import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_memory_fabric import MemoryFabricStore


class MemoryFabricTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.memory = MemoryFabricStore(root / "memory.sqlite3", self.fabric)

    def tearDown(self):
        self.tmp.cleanup()

    def test_encode_and_recall_differentiated_memory(self):
        semantic = self.memory.encode(
            kind="semantic",
            subject="Deployment safety",
            content="Runtime deployment stays behind health checks and explicit approval.",
            tags=["deployment", "safety", "approval"],
            importance=0.9,
            confidence=0.95,
        )["memory"]
        self.memory.encode(
            kind="procedural",
            subject="Deploy runtime safely",
            content="Validate, stage, health check, then expose an approved deployment candidate.",
            tags=["deployment", "procedure"],
            importance=0.8,
            confidence=0.9,
        )
        result = self.memory.recall(query="deployment approval health", kinds=["semantic"], limit=5)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["items"][0]["memory_id"], semantic["memory_id"])
        self.assertEqual(result["items"][0]["kind"], "semantic")
        self.assertGreater(result["items"][0]["access_count"], 0)

    def test_relations_and_consolidation_keep_provenance(self):
        a = self.memory.encode(
            kind="episodic", subject="Test run A", content="Health gate passed after update.", tags=["update", "health"], importance=0.7
        )["memory"]
        b = self.memory.encode(
            kind="episodic", subject="Test run B", content="Rollback remained available during update.", tags=["update", "rollback"], importance=0.8
        )["memory"]
        linked = self.memory.relate(source_id=a["memory_id"], target_id=b["memory_id"], relation="followed_by", weight=0.85)
        self.assertTrue(linked["ok"])
        consolidated = self.memory.consolidate([a["memory_id"], b["memory_id"]])
        self.assertEqual(consolidated["source_count"], 2)
        self.assertEqual(consolidated["memory"]["kind"], "semantic")
        links = self.memory.links_for(consolidated["memory"]["memory_id"])
        self.assertEqual(sum(1 for x in links if x["relation"] == "consolidated_from"), 2)

    def test_decay_changes_salience_not_content_and_archive_is_soft(self):
        record = self.memory.encode(
            kind="semantic", subject="Stable fact", content="Content must survive salience decay.", importance=0.6, salience=0.8
        )["memory"]
        decay = self.memory.decay(factor=0.75)
        after = self.memory.get(record["memory_id"])
        self.assertTrue(decay["ok"])
        self.assertEqual(after["content"], record["content"])
        self.assertLess(after["salience"], record["salience"])
        archived = self.memory.archive(record["memory_id"])
        self.assertEqual(archived["status"], "archived")
        self.assertEqual(self.memory.get(record["memory_id"])["content"], record["content"])
        self.assertEqual(self.memory.recall(query="Stable fact")["count"], 0)

    def test_relational_memory_activates_relational_fabric(self):
        self.memory.encode(
            kind="relational",
            subject="Person relationship",
            content="Thor and Els are linked by a sourced historical relationship.",
            tags=["relationship", "identity"],
            importance=0.8,
            confidence=0.9,
        )
        state = self.fabric.snapshot(event_limit=20, memory_limit=5)
        activation = {
            item["fabric_id"]: float(item["activation"])
            for item in state["nodes"]
        }
        self.assertGreater(activation["relational_memory"], 0.0)
        relation_events = [
            item
            for item in state["events"]
            if item["event_type"] == "SIGNAL"
            and item["target"] == "relational_memory"
            and item["payload"].get("signal_kind") == "memory-encode"
            and item["payload"].get("kind") == "relational"
        ]
        self.assertTrue(relation_events)
        self.assertGreater(activation["knowledge"], 0.0)

    def test_person_and_session_context_can_scope_recall(self):
        self.memory.encode(kind="working", subject="Person A context", content="Alpha context", person_ref="person-a", session_ref="session-1")
        self.memory.encode(kind="working", subject="Person B context", content="Beta context", person_ref="person-b", session_ref="session-2")
        result = self.memory.recall(query="context", kinds=["working"], person_ref="person-a", session_ref="session-1")
        self.assertTrue(result["items"])
        self.assertTrue(all(item["person_ref"] in {None, "person-a"} for item in result["items"]))
        self.assertTrue(all(item["session_ref"] in {None, "session-1"} for item in result["items"]))


if __name__ == "__main__":
    unittest.main()
