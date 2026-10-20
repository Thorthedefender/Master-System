import tempfile
import unittest
from pathlib import Path

from services.ingest.msc_ingest_projection_store import IngestProjectionStore


class NativeIngestProjectionTests(unittest.TestCase):
    def test_native_projection_does_not_require_external_adapter_configuration(self):
        with tempfile.TemporaryDirectory(prefix="msc-native-projection-") as td:
            store = IngestProjectionStore(Path(td) / "ingest-projections.sqlite3")
            job = {
                "id": "ing-native",
                "source_name": "thor-engine-config.json",
                "source_sha256": "a" * 64,
                "source_project": "Learning Thor",
            }
            artifact = {
                "id": "art-native",
                "job_id": "ing-native",
                "relative_path": "engines/conversation-decoder/engine-config.json",
                "sha256": "b" * 64,
                "media_type": "application/json",
                "domain": "knowledge",
                "artifact_type": "engine_configuration",
                "status": "APPROVED",
                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                "people": [
                    {
                        "person_ref": "thor",
                        "relationship_role": "author",
                        "confidence": 1.0,
                        "source": "owner_review",
                    },
                    {
                        "person_ref": "els",
                        "relationship_role": "participant",
                        "confidence": 0.95,
                        "source": "owner_review",
                    },
                ],
                "related_person_refs": ["thor", "els"],
                "metadata": {
                    "multimodal": {
                        "modality": "text",
                        "media_type": "application/json",
                    }
                },
            }

            store.register_evidence(job, artifact)
            store.register_context_projections(job, artifact)
            store.mark_learning(
                job,
                artifact,
                status="source_registered",
                detail={"source_id": "learn-src-test"},
            )
            fingerprint = store.artifact_state("art-native")["evidence"]["fingerprint"]
            store.record_projection(
                "art-native",
                "memory_provenance",
                "stored",
                fingerprint=fingerprint,
                detail={"memory_id": "memory-test"},
            )

            state = store.artifact_state("art-native")
            self.assertTrue(state["core_projection_complete"])
            by_destination = {
                item["destination"]: item
                for item in state["projections"]
            }
            self.assertEqual(by_destination["evidence"]["status"], "stored")
            self.assertEqual(by_destination["learning"]["status"], "source_registered")
            self.assertEqual(by_destination["project_context"]["status"], "linked")
            self.assertEqual(
                by_destination["project_context"]["detail"]["project"],
                "Learning Thor",
            )
            self.assertEqual(
                by_destination["identity_context"]["status"],
                "raw_reference_only",
            )
            self.assertEqual(
                set(by_destination["identity_context"]["detail"]["person_refs"]),
                {"thor", "els"},
            )
            self.assertEqual(
                by_destination["system_registry"]["status"],
                "pending_content_analysis",
            )
            self.assertIsNotNone(state["system_candidate"])
            self.assertEqual(
                state["system_candidate"]["analysis_status"],
                "pending_content_analysis",
            )

    def test_trusted_learning_thor_decoder_forces_system_registry_candidate(self):
        with tempfile.TemporaryDirectory(prefix="msc-native-projection-") as td:
            store = IngestProjectionStore(
                Path(td) / "ingest-projections.sqlite3"
            )
            job = {
                "id": "ing-lt-decoder",
                "source_name": "LearningThor.zip",
                "source_sha256": "a" * 64,
                "source_project": "Learning Thor",
            }
            artifact = {
                "id": "art-lt-decoder",
                "job_id": "ing-lt-decoder",
                "relative_path": "Decoder/Learning_Thor_Decoder.md",
                "sha256": "b" * 64,
                "media_type": "text/markdown",
                "domain": "archive",
                "artifact_type": "decoder_model",
                "status": "STAGED",
                "disposition": "AUTO_STAGE",
                "people": [],
                "related_person_refs": [],
                "metadata": {
                    "package": {
                        "trusted_package_manifest": True,
                        "artifact_class": "DECODER",
                    },
                    "content_analysis": {
                        "status": "parsed",
                        "system_definition_candidate": False,
                        "system_signals": [],
                    },
                },
            }
            store.register_evidence(job, artifact)
            store.register_context_projections(job, artifact)
            state = store.artifact_state("art-lt-decoder")
            self.assertIsNotNone(state["system_candidate"])
            self.assertEqual(
                state["system_candidate"]["analysis_status"],
                "candidate_ready_for_owner_review",
            )
            projection = next(
                item
                for item in state["projections"]
                if item["destination"] == "system_registry"
            )
            self.assertEqual(
                projection["status"],
                "candidate_ready_for_owner_review",
            )
            self.assertTrue(
                projection["detail"][
                    "trusted_learning_thor_system_candidate"
                ]
            )
            self.assertEqual(
                projection["detail"]["artifact_class"],
                "DECODER",
            )

    def test_learning_thor_daily_growth_log_does_not_become_system_candidate(self):
        with tempfile.TemporaryDirectory(prefix="msc-native-projection-") as td:
            store = IngestProjectionStore(
                Path(td) / "ingest-projections.sqlite3"
            )
            job = {
                "id": "ing-lt-growth-daily",
                "source_name": "LearningThor.zip",
                "source_sha256": "a" * 64,
                "source_project": "Learning Thor",
            }
            artifact = {
                "id": "art-lt-growth-daily",
                "job_id": "ing-lt-growth-daily",
                "relative_path": (
                    "Growth Engine Runtime/Daily/"
                    "GE_Current_Day_Event_Register_2026-09-14.jsonl"
                ),
                "sha256": "b" * 64,
                "media_type": "application/x-ndjson",
                "domain": "growth",
                "artifact_type": "growth_data",
                "status": "STAGED",
                "disposition": "AUTO_STAGE",
                "people": [],
                "related_person_refs": ["Thor"],
                "metadata": {
                    "package": {
                        "trusted_package_manifest": True,
                        "artifact_class": (
                            "GROWTH_ENGINE_RUNTIME_OR_CONFIG"
                        ),
                    },
                    "content_analysis": {
                        "status": "parsed_sample",
                        "system_definition_candidate": False,
                        "system_signals": [],
                    },
                },
            }
            store.register_evidence(job, artifact)
            store.register_context_projections(job, artifact)
            state = store.artifact_state("art-lt-growth-daily")
            self.assertIsNone(state["system_candidate"])
            self.assertFalse(
                any(
                    item["destination"] == "system_registry"
                    for item in state["projections"]
                )
            )

    def test_coverage_is_scoped_to_requested_artifact_ids(self):
        with tempfile.TemporaryDirectory(prefix="msc-native-projection-") as td:
            store = IngestProjectionStore(Path(td) / "ingest-projections.sqlite3")
            job = {
                "id": "ing-coverage",
                "source_name": "coverage.zip",
                "source_sha256": "a" * 64,
                "source_project": "Learning Thor",
            }

            def artifact(artifact_id):
                return {
                    "id": artifact_id,
                    "job_id": "ing-coverage",
                    "relative_path": artifact_id + ".txt",
                    "sha256": ("b" if artifact_id == "art-complete" else "c") * 64,
                    "media_type": "text/plain",
                    "domain": "knowledge",
                    "artifact_type": "document",
                    "status": "APPROVED",
                    "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                    "people": [],
                    "related_person_refs": [],
                    "metadata": {},
                }

            complete = artifact("art-complete")
            store.register_evidence(job, complete)
            store.mark_learning(job, complete, status="source_registered")
            fingerprint = store.artifact_state("art-complete")["evidence"]["fingerprint"]
            store.record_projection(
                "art-complete",
                "memory_provenance",
                "stored",
                fingerprint=fingerprint,
            )

            failed = artifact("art-failed")
            store.register_evidence(job, failed)
            store.mark_learning(job, failed, status="failed")

            retired = artifact("art-retired")
            store.register_evidence(job, retired)
            store.mark_learning(job, retired, status="rejected")

            coverage = store.coverage([
                "art-complete",
                "art-failed",
                "art-retired",
                "art-missing",
            ])
            self.assertFalse(coverage["ok"])
            self.assertEqual(coverage["artifacts_requested"], 4)
            self.assertEqual(coverage["evidence_present"], 3)
            self.assertEqual(coverage["core_complete"], 1)
            self.assertEqual(coverage["retired"], 1)
            self.assertEqual(coverage["core_incomplete"], 1)
            self.assertEqual(coverage["missing"], 1)
            self.assertEqual(coverage["missing_ids"], ["art-missing"])
            self.assertEqual(
                coverage["core_failures"],
                [{
                    "artifact_id": "art-failed",
                    "destination": "learning",
                    "status": "failed",
                }],
            )

    def test_identity_projection_requires_resolved_canonical_mentions(self):
        with tempfile.TemporaryDirectory(prefix="msc-native-projection-") as td:
            store = IngestProjectionStore(Path(td) / "ingest-projections.sqlite3")
            job = {
                "id": "ing-identity",
                "source_name": "conversation.png",
                "source_sha256": "1" * 64,
                "source_project": "Learning Thor",
            }
            artifact = {
                "id": "art-identity",
                "job_id": "ing-identity",
                "relative_path": "conversation.png",
                "sha256": "2" * 64,
                "media_type": "image/png",
                "domain": "knowledge",
                "artifact_type": "raw_evidence",
                "status": "APPROVED",
                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                "people": [{
                    "person_ref": "Els",
                    "relationship_role": "participant",
                    "confidence": 0.95,
                    "source": "package",
                }],
                "related_person_refs": ["Els"],
                "identity_mentions": [{
                    "mention_id": "mention-els",
                    "raw_text": "Els",
                    "relationship_role": "participant",
                    "confidence": 0.95,
                    "status": "resolved",
                    "resolved_person_id": "person-els",
                }],
                "metadata": {},
            }
            store.register_evidence(job, artifact)
            store.register_context_projections(job, artifact)
            state = store.artifact_state("art-identity")
            identity = next(
                item for item in state["projections"]
                if item["destination"] == "identity_context"
            )
            self.assertEqual(identity["status"], "linked")
            self.assertEqual(
                identity["detail"]["resolved_person_ids"],
                ["person-els"],
            )
            self.assertEqual(identity["detail"]["person_refs"], ["Els"])

    def test_learning_failure_is_visible_and_core_projection_is_not_complete(self):
        with tempfile.TemporaryDirectory(prefix="msc-native-projection-") as td:
            store = IngestProjectionStore(Path(td) / "ingest-projections.sqlite3")
            job = {
                "id": "ing-failed-learning",
                "source_name": "conversation.txt",
                "source_sha256": "c" * 64,
                "source_project": "Learning Thor",
            }
            artifact = {
                "id": "art-failed-learning",
                "job_id": "ing-failed-learning",
                "relative_path": "conversation.txt",
                "sha256": "d" * 64,
                "media_type": "text/plain",
                "domain": "knowledge",
                "artifact_type": "conversation",
                "status": "APPROVED",
                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                "people": [],
                "related_person_refs": [],
                "metadata": {},
            }

            store.register_evidence(job, artifact)
            store.register_context_projections(job, artifact)
            store.mark_learning(
                job,
                artifact,
                status="failed",
                detail={"error": "simulated learning failure"},
            )
            state = store.artifact_state("art-failed-learning")
            self.assertFalse(state["core_projection_complete"])
            learning = next(
                item for item in state["projections"]
                if item["destination"] == "learning"
            )
            self.assertEqual(learning["status"], "failed")
            self.assertIn("simulated", learning["detail"]["error"])


if __name__ == "__main__":
    unittest.main()
