import hashlib
import sqlite3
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
        self.assertEqual(after["content_sha256"], record["content_sha256"])
        self.assertEqual(
            after["content_sha256"],
            hashlib.sha256(record["content"].encode("utf-8")).hexdigest(),
        )
        self.assertLess(after["salience"], record["salience"])
        archived = self.memory.archive(record["memory_id"])
        self.assertEqual(archived["status"], "archived")
        self.assertEqual(self.memory.get(record["memory_id"])["content"], record["content"])
        self.assertEqual(self.memory.recall(query="Stable fact")["count"], 0)

    def test_health_verifies_content_hashes_and_detects_tampering(self):
        record = self.memory.encode(
            kind="semantic",
            subject="Durable fact",
            content="This exact content is protected by an integrity hash.",
            source_kind="unit-test",
            source_ref="fact:1",
        )["memory"]
        self.assertEqual(
            record["content_sha256"],
            hashlib.sha256(record["content"].encode("utf-8")).hexdigest(),
        )

        health = self.memory.health(deep=True)
        self.assertTrue(health["ok"], health)
        self.assertEqual(health["status"], "healthy")
        self.assertEqual(health["missing_content_hashes"], 0)
        self.assertEqual(health["content_hashes_verified"], 1)
        self.assertEqual(health["content_hash_mismatches"], [])

        with self.memory._connect() as con:
            con.execute(
                "UPDATE memories SET content=? WHERE memory_id=?",
                ("tampered content", record["memory_id"]),
            )

        tampered = self.memory.health(deep=True)
        self.assertFalse(tampered["ok"], tampered)
        self.assertEqual(
            tampered["content_hash_mismatches"],
            [record["memory_id"]],
        )

    def test_provenance_update_refreshes_content_hash(self):
        first = self.memory.upsert_provenance(
            source_ref="artifact-1",
            subject="Ingest evidence",
            content="Initial factual provenance.",
            tags=["ingest", "provenance"],
        )
        first_memory = first["memory"]
        self.assertFalse(first["deduplicated"])
        self.assertEqual(
            first_memory["content_sha256"],
            hashlib.sha256(b"Initial factual provenance.").hexdigest(),
        )

        updated = self.memory.upsert_provenance(
            source_ref="artifact-1",
            subject="Ingest evidence",
            content="Corrected factual provenance after metadata reprojection.",
            tags=["ingest", "provenance", "corrected"],
        )
        updated_memory = updated["memory"]
        self.assertTrue(updated["deduplicated"])
        self.assertEqual(updated_memory["memory_id"], first_memory["memory_id"])
        self.assertNotEqual(
            updated_memory["content_sha256"],
            first_memory["content_sha256"],
        )
        self.assertEqual(
            updated_memory["content_sha256"],
            hashlib.sha256(
                b"Corrected factual provenance after metadata reprojection."
            ).hexdigest(),
        )
        self.assertTrue(self.memory.health(deep=True)["ok"])

    def test_verified_backup_preserves_memory_rows_and_integrity(self):
        record = self.memory.encode(
            kind="episodic",
            subject="Backup event",
            content="The backup must preserve this memory exactly.",
            importance=0.9,
            confidence=0.95,
        )["memory"]
        result = self.memory.backup(label="round durability")
        self.assertTrue(result["ok"])
        backup = result["backup"]
        self.assertTrue(backup["verified"], backup)
        self.assertEqual(backup["source_memory_count"], 1)
        self.assertEqual(backup["backup_memory_count"], 1)
        self.assertTrue(backup["counts_match"])
        self.assertEqual(backup["source_counts"], backup["backup_counts"])
        self.assertEqual(backup["content_hash_mismatches"], [])
        self.assertGreaterEqual(backup["backup_counts"]["events"], 1)
        self.assertEqual(len(backup["sha256"]), 64)

        backup_path = Path(backup["backup_path"])
        metadata_path = Path(result["metadata_path"])
        self.assertTrue(backup_path.is_file())
        self.assertTrue(metadata_path.is_file())
        self.assertEqual(
            hashlib.sha256(backup_path.read_bytes()).hexdigest(),
            backup["sha256"],
        )
        with sqlite3.connect(backup_path) as con:
            row = con.execute(
                "SELECT content,content_sha256 FROM memories WHERE memory_id=?",
                (record["memory_id"],),
            ).fetchone()
            self.assertEqual(row[0], record["content"])
            self.assertEqual(row[1], record["content_sha256"])
            self.assertEqual(
                con.execute("PRAGMA quick_check").fetchone()[0],
                "ok",
            )

    def test_old_memory_database_is_migrated_and_hashes_backfilled(self):
        with tempfile.TemporaryDirectory(prefix="msc-memory-old-") as td:
            root = Path(td)
            db = root / "memory.sqlite3"
            with sqlite3.connect(db) as con:
                con.executescript(
                    """
                    CREATE TABLE memories (
                        memory_id TEXT PRIMARY KEY,
                        kind TEXT NOT NULL,
                        subject TEXT NOT NULL,
                        content TEXT NOT NULL,
                        tags_json TEXT NOT NULL,
                        importance REAL NOT NULL,
                        confidence REAL NOT NULL,
                        salience REAL NOT NULL,
                        status TEXT NOT NULL,
                        source_kind TEXT,
                        source_ref TEXT,
                        person_ref TEXT,
                        session_ref TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        last_accessed_at TEXT,
                        access_count INTEGER NOT NULL DEFAULT 0
                    );
                    INSERT INTO memories VALUES(
                        'legacy-memory','semantic','Legacy fact','Original legacy content',
                        '[]',0.8,0.9,0.7,'active','legacy','legacy:1',NULL,NULL,
                        '2026-01-01T00:00:00+00:00','2026-01-01T00:00:00+00:00',NULL,0
                    );
                    """
                )

            migrated = MemoryFabricStore(db)
            record = migrated.get("legacy-memory")
            self.assertIsNotNone(record)
            self.assertEqual(
                record["content_sha256"],
                hashlib.sha256(
                    b"Original legacy content"
                ).hexdigest(),
            )
            health = migrated.health(deep=True)
            self.assertTrue(health["ok"], health)
            self.assertEqual(health["content_hashes_verified"], 1)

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


    def test_source_ref_lookup_materializes_exact_provenance(self):
        first = self.memory.upsert_provenance(
            source_ref="artifact-a",
            subject="Artifact A",
            content="Exact provenance A",
            tags=["ingest"],
        )["memory"]
        self.memory.upsert_provenance(
            source_ref="artifact-b",
            subject="Artifact B",
            content="Exact provenance B",
            tags=["ingest"],
        )
        self.memory.encode(
            kind="semantic",
            subject="Unrelated source kind",
            content="Must not be returned by ingest provenance lookup.",
            source_kind="owner_note",
            source_ref="artifact-a",
        )

        rows = self.memory.by_source_refs(
            "ingest_artifact",
            ["artifact-a", "missing-artifact"],
            kind="provenance",
        )
        self.assertEqual([row["memory_id"] for row in rows], [first["memory_id"]])
        self.assertEqual(rows[0]["content"], "Exact provenance A")

        self.memory.archive(first["memory_id"])
        self.assertEqual(
            self.memory.by_source_refs(
                "ingest_artifact",
                ["artifact-a"],
                kind="provenance",
            ),
            [],
        )
        archived = self.memory.by_source_refs(
            "ingest_artifact",
            ["artifact-a"],
            kind="provenance",
            include_archived=True,
        )
        self.assertEqual(len(archived), 1)
        self.assertEqual(archived[0]["status"], "archived")

    def test_person_and_session_context_can_scope_recall(self):
        self.memory.encode(kind="working", subject="Person A context", content="Alpha context", person_ref="person-a", session_ref="session-1")
        self.memory.encode(kind="working", subject="Person B context", content="Beta context", person_ref="person-b", session_ref="session-2")
        result = self.memory.recall(query="context", kinds=["working"], person_ref="person-a", session_ref="session-1")
        self.assertTrue(result["items"])
        self.assertTrue(all(item["person_ref"] in {None, "person-a"} for item in result["items"]))
        self.assertTrue(all(item["session_ref"] in {None, "session-1"} for item in result["items"]))


if __name__ == "__main__":
    unittest.main()
