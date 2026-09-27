import unittest

import server_runtime


class _ProjectionStore:
    def artifact_state(self, artifact_id):
        return {
            "ok": True,
            "artifact_id": artifact_id,
            "projections": [
                {
                    "destination": "evidence",
                    "status": "stored",
                    "detail": {"sha256": "b" * 64},
                },
                {
                    "destination": "learning",
                    "status": "source_registered",
                    "detail": {"source_id": "learn-src-1"},
                },
                {
                    "destination": "memory_provenance",
                    "status": "stored",
                    "detail": {"memory_id": "memory-1"},
                },
            ],
        }


class _LearningStore:
    def state(self, limit=500):
        return {
            "sources": [
                {
                    "source_id": "learn-src-1",
                    "source_kind": "ingest_artifact",
                    "source_ref": "art-lineage-1",
                    "status": "registered",
                }
            ],
            "observations": [
                {
                    "observation_id": "learn-obs-1",
                    "source_id": "learn-src-1",
                    "feature_type": "artifact.content_structure",
                    "review_state": "pending",
                    "training_status": "waiting_learning_review",
                    "confidence": 0.95,
                    "derivation_type": "extracted",
                    "extractor": "test-extractor",
                }
            ],
        }


class _IdentityStore:
    def list_mentions(self, limit=2000):
        return [
            {
                "mention_id": "mention-1",
                "source_kind": "ingest_artifact",
                "source_ref": "art-lineage-1",
                "raw_text": "Els",
                "relationship_role": "participant",
                "status": "resolved",
                "resolved_person_id": "person-els",
                "resolution_basis": "alias",
            }
        ]


class _MemoryStore:
    def by_source_refs(
        self,
        source_kind,
        source_refs,
        *,
        kind=None,
        include_archived=False,
        limit=500,
    ):
        self.last_query = {
            "source_kind": source_kind,
            "source_refs": set(source_refs),
            "kind": kind,
            "include_archived": include_archived,
            "limit": limit,
        }
        return [
            {
                "memory_id": "memory-1",
                "kind": "provenance",
                "subject": "Ingest provenance · engines/decoder/config.json",
                "status": "active",
                "source_kind": "ingest_artifact",
                "source_ref": "art-lineage-1",
                "person_ref": "person-els",
            }
        ]


class _SystemRegistry:
    def state(self, limit=1000):
        return {
            "systems": [
                {
                    "system_id": "system-1",
                    "title": "Thor Decoder",
                    "system_kind": "engine",
                    "status": "pending_owner_review",
                    "source_artifact_id": "art-lineage-1",
                    "relative_path": "engines/decoder/config.json",
                    "learning_observation_id": "learn-obs-1",
                }
            ]
        }


class FabricLineageVisualizerTests(unittest.TestCase):
    def setUp(self):
        self.original_get = server_runtime._json_get
        self.original_projection = server_runtime.INGEST_PROJECTION_STORE
        self.original_learning = server_runtime.LEARNING_STORE
        self.original_identity = server_runtime.IDENTITY_STORE
        self.original_systems = server_runtime.SYSTEM_REGISTRY
        self.original_memory = server_runtime.cognitive.integrated.MEMORY_STORE

        server_runtime.INGEST_PROJECTION_STORE = _ProjectionStore()
        server_runtime.LEARNING_STORE = _LearningStore()
        server_runtime.IDENTITY_STORE = _IdentityStore()
        server_runtime.SYSTEM_REGISTRY = _SystemRegistry()
        server_runtime.cognitive.integrated.MEMORY_STORE = _MemoryStore()

        def fake_get(url, timeout=8.0):
            if "/api/ingest/jobs?" in url:
                return 200, {
                    "ok": True,
                    "jobs": [
                        {
                            "id": "ing-lineage-1",
                            "source_name": "Learning Thor",
                            "source_project": "Learning Thor",
                            "status": "APPROVED",
                            "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                        }
                    ],
                }
            if url.endswith("/api/ingest/jobs/ing-lineage-1"):
                return 200, {
                    "ok": True,
                    "job": {
                        "id": "ing-lineage-1",
                        "source_name": "Learning Thor",
                        "source_project": "Learning Thor",
                        "source_sha256": "a" * 64,
                        "status": "APPROVED",
                        "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                        "artifacts": [
                            {
                                "id": "art-lineage-1",
                                "relative_path": "engines/decoder/config.json",
                                "sha256": "b" * 64,
                                "domain": "knowledge",
                                "artifact_type": "engine_configuration",
                                "status": "APPROVED",
                                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                            }
                        ],
                    },
                }
            return 404, {"ok": False, "error": "unexpected_url", "url": url}

        server_runtime._json_get = fake_get

    def tearDown(self):
        server_runtime._json_get = self.original_get
        server_runtime.INGEST_PROJECTION_STORE = self.original_projection
        server_runtime.LEARNING_STORE = self.original_learning
        server_runtime.IDENTITY_STORE = self.original_identity
        server_runtime.SYSTEM_REGISTRY = self.original_systems
        server_runtime.cognitive.integrated.MEMORY_STORE = self.original_memory

    def test_ingest_lineage_normalizes_cross_fabric_objects(self):
        graph = server_runtime.fabric_ingest_lineage_state(limit=10)
        self.assertTrue(graph["ok"], graph)
        self.assertEqual(graph["schema"], "MSC-FABRIC-VISUALIZER-1.0")
        self.assertEqual(graph["mode"], "ingest_lineage")
        self.assertEqual(graph["summary"]["jobs"], 1)
        self.assertEqual(graph["summary"]["artifacts"], 1)

        by_id = {node["id"]: node for node in graph["nodes"]}
        self.assertIn("job:ing-lineage-1", by_id)
        self.assertIn("artifact:art-lineage-1", by_id)
        self.assertIn("projection:art-lineage-1:evidence", by_id)
        self.assertIn("projection:art-lineage-1:learning", by_id)
        self.assertIn("projection:art-lineage-1:memory_provenance", by_id)
        self.assertIn("memory:memory-1", by_id)
        self.assertIn("learning:learn-obs-1", by_id)
        self.assertIn("mention:mention-1", by_id)
        self.assertIn("system:system-1", by_id)

        self.assertEqual(
            by_id["mention:mention-1"]["detail"]["resolved_person_id"],
            "person-els",
        )
        self.assertEqual(
            by_id["learning:learn-obs-1"]["detail"]["training_status"],
            "waiting_learning_review",
        )
        self.assertEqual(
            by_id["system:system-1"]["status"],
            "pending_owner_review",
        )

        edge_triples = {
            (edge["source"], edge["target"], edge["kind"])
            for edge in graph["edges"]
        }
        self.assertIn(
            ("job:ing-lineage-1", "artifact:art-lineage-1", "contains"),
            edge_triples,
        )
        self.assertIn(
            (
                "artifact:art-lineage-1",
                "projection:art-lineage-1:evidence",
                "projects_to",
            ),
            edge_triples,
        )
        self.assertIn(
            (
                "projection:art-lineage-1:memory_provenance",
                "memory:memory-1",
                "materialized_as",
            ),
            edge_triples,
        )
        self.assertIn(
            (
                "artifact:art-lineage-1",
                "learning:learn-obs-1",
                "learning_candidate",
            ),
            edge_triples,
        )
        self.assertEqual(graph["policy"]["ingest_access"], "http_api_only")
        self.assertFalse(graph["policy"]["raw_source_bytes_embedded"])

    def test_ingest_lineage_fails_closed_when_ingest_inventory_is_unavailable(self):
        server_runtime._json_get = lambda *_args, **_kwargs: (
            503,
            {"ok": False, "error": "offline"},
        )
        graph = server_runtime.fabric_ingest_lineage_state(limit=10)
        self.assertFalse(graph["ok"])
        self.assertEqual(graph["error"], "ingest_inventory_unavailable")
        self.assertEqual(graph["nodes"], [])
        self.assertEqual(graph["edges"], [])


if __name__ == "__main__":
    unittest.main()
