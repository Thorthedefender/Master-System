import tempfile
import unittest
from pathlib import Path

from services.learning.msc_learning_store import LearningFabricStore


class LearningFabricStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = LearningFabricStore(Path(self.temp.name) / "learning.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def test_candidate_must_be_approved_before_retrieval_context(self):
        source = self.store.register_source(
            source_kind="ingest_artifact",
            source_ref="art-example",
            modality="audio",
            person_id="person-example",
            content_sha256="a" * 64,
            metadata={"relative_path": "voice.m4a", "raw_bytes": False},
        )
        observation = self.store.add_observation(
            source_id=source["source_id"],
            feature_type="voice.prosody.cadence",
            value={"pace": "measured"},
            confidence=0.73,
            derivation_type="inferred",
            extractor="test-model-v1",
        )
        self.assertEqual(observation["review_state"], "pending")
        self.assertEqual(self.store.context(person_id="person-example")["count"], 0)

        reviewed = self.store.review_observation(
            observation["observation_id"], "approved", "owner-admin", "verified"
        )
        self.assertEqual(reviewed["review_state"], "approved")
        self.assertEqual(len(reviewed["reviews"]), 1)

        context = self.store.context(person_id="person-example")
        self.assertEqual(context["count"], 1)
        self.assertEqual(context["items"][0]["feature_type"], "voice.prosody.cadence")
        self.assertEqual(context["items"][0]["source_ref"], "art-example")
        self.assertTrue(context["policy"]["source_provenance_included"])
        self.assertFalse(context["policy"]["raw_source_bytes_included"])

    def test_superseded_source_is_excluded_from_approved_context(self):
        source = self.store.register_source(
            source_kind="ingest_artifact",
            source_ref="art-stale",
            modality="image",
            person_id="person-example",
            content_sha256="b" * 64,
            metadata={"relative_path": "stale.jpg"},
        )
        observation = self.store.add_observation(
            source_id=source["source_id"],
            feature_type="image.visual_characteristics",
            value={"candidate": "legacy"},
            confidence=0.88,
            derivation_type="inferred",
            extractor="test-model-v1",
            review_state="approved",
        )
        self.assertEqual(observation["review_state"], "approved")
        self.assertEqual(self.store.context(person_id="person-example")["count"], 1)

        retired = self.store.set_source_status(
            "ingest_artifact",
            "art-stale",
            "superseded",
            metadata_patch={"superseded_by_artifact_id": "art-trusted"},
        )
        self.assertIsNotNone(retired)
        self.assertEqual(retired["status"], "superseded")
        self.assertEqual(
            retired["metadata"]["superseded_by_artifact_id"],
            "art-trusted",
        )
        self.assertEqual(self.store.context(person_id="person-example")["count"], 0)
        with self.assertRaisesRegex(ValueError, "active registered source"):
            self.store.add_observation(
                source_id=source["source_id"],
                feature_type="image.visual_characteristics",
                value={"candidate": "should-not-be-added"},
                confidence=0.4,
                derivation_type="inferred",
                extractor="test-model-v2",
            )

        state = self.store.state()
        self.assertEqual(state["summary"]["sources"], 1)
        self.assertEqual(state["summary"]["active_sources"], 0)
        self.assertEqual(state["summary"]["superseded_sources"], 1)

    def test_extracted_candidate_registration_is_idempotent_and_preserves_review(self):
        source = self.store.register_source(
            source_kind="ingest_artifact",
            source_ref="art-config",
            modality="text",
            content_sha256="c" * 64,
            metadata={"relative_path": "engine-config.json"},
        )
        first = self.store.register_candidate_observation(
            candidate_key="ingest-content:art-config:" + ("c" * 64),
            source_id=source["source_id"],
            feature_type="artifact.content_structure",
            value={"system_definition_candidate": True},
            confidence=0.99,
            derivation_type="extracted",
            extractor="msc-ingest-content-analysis-v1",
        )
        self.assertFalse(first["deduplicated"])
        self.assertEqual(first["review_state"], "pending")

        approved = self.store.review_observation(
            first["observation_id"],
            "approved",
            "owner-admin",
            "content structure verified",
        )
        self.assertEqual(approved["review_state"], "approved")

        second = self.store.register_candidate_observation(
            candidate_key="ingest-content:art-config:" + ("c" * 64),
            source_id=source["source_id"],
            feature_type="artifact.content_structure",
            value={"system_definition_candidate": True},
            confidence=0.99,
            derivation_type="extracted",
            extractor="msc-ingest-content-analysis-v1",
        )
        self.assertTrue(second["deduplicated"])
        self.assertEqual(second["observation_id"], first["observation_id"])
        self.assertEqual(second["review_state"], "approved")
        self.assertEqual(self.store.state()["summary"]["observations"], 1)

    def test_source_registration_is_idempotent_by_kind_and_reference(self):
        first = self.store.register_source(
            source_kind="ingest_artifact",
            source_ref="art-1",
            modality="image",
            metadata={"extraction_status": "metadata_only"},
        )
        second = self.store.register_source(
            source_kind="ingest_artifact",
            source_ref="art-1",
            modality="image",
            person_id="person-later-linked",
            metadata={"extraction_status": "metadata_only", "identity_link_status": "unverified"},
        )
        self.assertEqual(first["source_id"], second["source_id"])
        state = self.store.state()
        self.assertEqual(state["summary"]["sources"], 1)
        self.assertEqual(second["person_id"], "person-later-linked")
        self.assertTrue(state["policy"]["candidate_before_authority"])
        self.assertFalse(state["policy"]["automatic_authoritative_promotion"])


if __name__ == "__main__":
    unittest.main()
