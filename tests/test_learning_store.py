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

    def test_training_candidate_is_separate_from_learning_review_and_executes_nothing(self):
        source = self.store.register_source(
            source_kind="ingest_artifact",
            source_ref="art-training",
            modality="text",
            content_sha256="d" * 64,
            metadata={"relative_path": "engine-config.json"},
        )
        candidate = self.store.register_candidate_observation(
            candidate_key="ingest-content:art-training:" + ("d" * 64),
            source_id=source["source_id"],
            feature_type="artifact.content_structure",
            value={"training_candidate_eligible": True},
            confidence=0.99,
            derivation_type="extracted",
            extractor="msc-ingest-content-analysis-v1",
        )
        training = self.store.register_training_candidate(
            candidate["observation_id"],
            reason="ingest content structure candidate",
            metadata={"training_execution_performed": False},
        )
        self.assertEqual(training["status"], "waiting_learning_review")
        with self.assertRaisesRegex(ValueError, "approved Learning observation"):
            self.store.review_training_candidate(
                candidate["observation_id"],
                "approved",
                "owner-admin",
            )

        learned = self.store.review_observation(
            candidate["observation_id"],
            "approved",
            "owner-admin",
            "interpretation verified",
        )
        self.assertEqual(learned["review_state"], "approved")
        learned_detail = self.store.get_observation(candidate["observation_id"])
        self.assertEqual(
            learned_detail["training_candidate"]["status"],
            "pending",
        )

        curated = self.store.review_training_candidate(
            candidate["observation_id"],
            "approved",
            "owner-admin",
            "safe supervised example",
        )
        self.assertEqual(curated["status"], "approved")
        self.assertFalse(curated["metadata"]["training_execution_performed"])

        # If the learned interpretation is later invalidated, the curated
        # training example must stop being eligible automatically.
        self.store.review_observation(
            candidate["observation_id"],
            "outdated",
            "owner-admin",
            "source interpretation superseded",
        )
        detail = self.store.get_observation(candidate["observation_id"])
        self.assertEqual(detail["training_candidate"]["status"], "blocked")

        summary = self.store.state()["summary"]
        self.assertEqual(summary["training_candidates"], 1)
        self.assertEqual(summary["training_blocked"], 1)

    def test_training_pending_inventory_keeps_approved_observations_reviewable(self):
        source = self.store.register_source(
            source_kind="ingest_artifact",
            source_ref="art-training-inventory",
            modality="text",
            content_sha256="f" * 64,
            metadata={"relative_path": "training.txt"},
        )
        candidate = self.store.add_observation(
            source_id=source["source_id"],
            feature_type="training.example",
            value={"example": True},
            confidence=0.95,
            derivation_type="extracted",
            extractor="test",
            review_state="pending",
        )
        self.store.register_training_candidate(
            candidate["observation_id"],
            reason="eligible test example",
            metadata={"training_execution_performed": False},
        )
        self.store.review_observation(
            candidate["observation_id"],
            "approved",
            "owner-admin",
        )

        inventory = self.store.observation_inventory(
            review_state="approved",
            training_status="pending",
            limit=10,
            offset=0,
        )
        self.assertEqual(inventory["total"], 1)
        self.assertEqual(len(inventory["observations"]), 1)
        item = inventory["observations"][0]
        self.assertEqual(
            item["observation_id"],
            candidate["observation_id"],
        )
        self.assertEqual(item["review_state"], "approved")
        self.assertEqual(item["training_status"], "pending")

        self.store.review_training_candidate(
            candidate["observation_id"],
            "approved",
            "owner-admin",
        )
        after = self.store.observation_inventory(
            review_state="approved",
            training_status="pending",
            limit=10,
            offset=0,
        )
        self.assertEqual(after["total"], 0)
        self.assertEqual(after["observations"], [])

    def test_observation_inventory_supports_stable_paging(self):
        source = self.store.register_source(
            source_kind="ingest_artifact",
            source_ref="art-paged",
            modality="text",
            content_sha256="e" * 64,
            metadata={"relative_path": "paged.txt"},
        )
        created = []
        for index in range(5):
            item = self.store.add_observation(
                source_id=source["source_id"],
                feature_type=f"paged.feature.{index}",
                value={"index": index},
                confidence=1.0,
                derivation_type="extracted",
                extractor="test",
                review_state="approved",
            )
            created.append(item["observation_id"])

        page1 = self.store.list_observations(
            review_state="approved",
            source_kind="ingest_artifact",
            limit=2,
            offset=0,
        )
        page2 = self.store.list_observations(
            review_state="approved",
            source_kind="ingest_artifact",
            limit=2,
            offset=2,
        )
        page3 = self.store.list_observations(
            review_state="approved",
            source_kind="ingest_artifact",
            limit=2,
            offset=4,
        )
        ids = [
            item["observation_id"]
            for item in [*page1, *page2, *page3]
        ]
        self.assertEqual(len(page1), 2)
        self.assertEqual(len(page2), 2)
        self.assertEqual(len(page3), 1)
        self.assertEqual(set(ids), set(created))
        self.assertEqual(len(ids), len(set(ids)))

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
