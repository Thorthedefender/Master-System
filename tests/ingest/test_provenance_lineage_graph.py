from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from services.ingest.msc_ingest_projection_store import IngestProjectionStore


class ProvenanceLineageGraphTests(unittest.TestCase):
    def _fixture(self):
        digest = "a" * 64
        container_digest = "b" * 64
        occurrence_digest = "c" * 64
        job = {
            "id": "job-1",
            "source_name": "Learning Thor.zip",
            "source_sha256": container_digest,
            "source_project": "Learning Thor",
        }
        artifact = {
            "id": "artifact-1",
            "job_id": "job-1",
            "relative_path": "Learning Thor/Source Screenshots/shot-1.jpg",
            "sha256": digest,
            "domain": "multimodal",
            "artifact_type": "image",
            "media_type": "image/jpeg",
            "people": [],
            "related_person_refs": [],
            "status": "APPROVED",
            "disposition": "AUTO_STAGE",
            "metadata": {
                "raw_source_archive": {
                    "schema": "MSC-IMMUTABLE-SOURCE-ARCHIVE-1.0",
                    "archive_path": "/data/source-store/aa/source.jpg",
                    "sha256": digest,
                    "size_bytes": 12,
                    "immutable": True,
                    "write_once": True,
                    "derived_engines_may_rewrite": False,
                },
                "source_identity": {
                    "schema": "MSC-SOURCE-IDENTITY-1.0",
                    "identity_authority": "evidence_engine",
                    "hash_algorithm": "sha256",
                    "content_sha256": digest,
                    "content_identity": "sha256:" + digest,
                    "content_identity_path_independent": True,
                    "size_bytes": 12,
                    "occurrence_sha256": occurrence_digest,
                    "occurrence_identity": (
                        "source-occurrence:sha256:" + occurrence_digest
                    ),
                    "container_sha256": container_digest,
                    "container_identity": "sha256:" + container_digest,
                    "logical_path": (
                        "Learning Thor/Source Screenshots/shot-1.jpg"
                    ),
                    "trusted_manifest": True,
                    "manifest_declared_sha256": digest,
                    "manifest_hash_verified": True,
                    "evidence_anchor_id": "evidence-anchor-test",
                    "duplicate_credit_decided": True,
                    "credit_status": "canonical_anchor",
                    "incremental_evidence_credit": 1.0,
                    "derived_engines_may_rewrite": False,
                },
                "evidence_governor": {
                    "schema": "MSC-EVIDENCE-GOVERNOR-DUPLICATE-1.0",
                    "evidence_anchor_id": "evidence-anchor-test",
                    "anchor_basis": "exact_content_sha256",
                    "canonical_artifact_id": "artifact-1",
                    "canonical_content_sha256": digest,
                    "duplicate_of_artifact_id": None,
                    "credit_status": "canonical_anchor",
                    "incremental_evidence_credit": 1.0,
                    "is_canonical_anchor": True,
                    "duplicate_credit_decided": True,
                    "derived_engines_may_override": False,
                },
                "source_tier_assignment": {
                    "schema": "MSC-EVIDENCE-SOURCE-TIER-1.0",
                    "status": "assigned",
                    "normalized_tier": "tier1",
                    "declared_source_tier": "tier1",
                    "decision_basis": "trusted direct screenshot provenance",
                    "assignment_authority": "evidence_engine",
                },
            },
        }
        return job, artifact

    def test_authoritative_source_chain_reaches_derived_projections(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = IngestProjectionStore(Path(tmp) / "projection.sqlite3")
            job, artifact = self._fixture()
            store.register_evidence(job, artifact)
            store.record_projection(
                artifact["id"],
                "learning",
                "source_registered",
                fingerprint="learning-fp",
                detail={"source_id": "src-1"},
            )
            store.record_projection(
                artifact["id"],
                "memory_provenance",
                "stored",
                fingerprint="memory-fp",
                detail={"memory_id": "mem-1"},
            )

            graph = store.provenance_lineage(artifact["id"])
            self.assertTrue(graph["ok"])
            self.assertTrue(graph["lineage_complete"])
            self.assertEqual(
                graph["schema"],
                "MSC-PROVENANCE-LINEAGE-GRAPH-1.0",
            )
            self.assertEqual(
                graph["uncertainty"]["missing_authoritative_components"],
                [],
            )
            self.assertEqual(graph["uncertainty"]["inferred_components"], [])
            self.assertFalse(
                graph["policy"]["derived_engines_may_rewrite_source_facts"]
            )
            self.assertFalse(graph["policy"]["missing_components_are_inferred"])

            node_kinds = {
                item["kind"] for item in graph["nodes"]
            }
            self.assertTrue(
                {
                    "source_container",
                    "source_content",
                    "source_occurrence",
                    "immutable_archive",
                    "artifact",
                    "evidence_anchor",
                    "source_tier_assignment",
                    "native_projection",
                }.issubset(node_kinds)
            )
            edge_kinds = {
                item["kind"] for item in graph["edges"]
            }
            self.assertTrue(
                {
                    "contains_occurrence",
                    "instantiates_occurrence",
                    "archived_as",
                    "ingested_as",
                    "credited_to",
                    "assigned_source_tier",
                    "projects_to",
                }.issubset(edge_kinds)
            )

            state = store.artifact_state(artifact["id"])
            self.assertEqual(
                state["provenance_lineage"]["schema"],
                graph["schema"],
            )
            projection_nodes = [
                item
                for item in graph["nodes"]
                if item["kind"] == "native_projection"
            ]
            self.assertGreaterEqual(len(projection_nodes), 4)
            self.assertTrue(
                all(
                    item["detail"]["authority"] == "derived_projection"
                    for item in projection_nodes
                )
            )

    def test_missing_source_facts_remain_visible_unknowns(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = IngestProjectionStore(Path(tmp) / "projection.sqlite3")
            job = {
                "id": "job-legacy",
                "source_name": "legacy.txt",
                "source_sha256": "d" * 64,
                "source_project": "Learning Thor",
            }
            artifact = {
                "id": "artifact-legacy",
                "job_id": "job-legacy",
                "relative_path": "legacy.txt",
                "sha256": "e" * 64,
                "domain": "text",
                "artifact_type": "document",
                "media_type": "text/plain",
                "people": [],
                "related_person_refs": [],
                "status": "APPROVED",
                "disposition": "AUTO_STAGE",
                "metadata": {},
            }
            store.register_evidence(job, artifact)

            graph = store.provenance_lineage(artifact["id"])
            self.assertTrue(graph["ok"])
            self.assertFalse(graph["lineage_complete"])
            self.assertEqual(graph["uncertainty"]["status"], "partial")
            self.assertIn(
                "source_occurrence_identity",
                graph["uncertainty"]["missing_authoritative_components"],
            )
            self.assertEqual(graph["uncertainty"]["inferred_components"], [])
            self.assertNotIn(
                "source_occurrence",
                {item["kind"] for item in graph["nodes"]},
            )


if __name__ == "__main__":
    unittest.main()
