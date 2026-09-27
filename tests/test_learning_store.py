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

    def test_superseded_source_is_preserved_but_excluded_from_context(self):
        stale = self.store.register_source(
            source_kind="ingest_artifact",
            source_ref="art-stale",
            modality="image",
            person_id="person-example",
            content_sha256="d" * 64,
        )
        observation = self.store.add_observation(
            source_id=stale["source_id"],
            feature_type="image.example",
            value={"candidate": True},
            confidence=0.8,
            derivation_type="extracted",
            extractor="test-image-model",
        )
        self.store.review_observation(
            observation["observation_id"], "approved", "owner-admin", "accepted before provenance repair"
        )
        self.assertEqual(self.store.context(person_id="person-example")["count"], 1)

        winner = self.store.register_source(
            source_kind="ingest_artifact",
            source_ref="art-trusted",
            modality="image",
            person_id="person-example",
            content_sha256="d" * 64,
            metadata={"package": {"trusted_package_manifest": True}},
        )
        retired = self.store.reconcile_trusted_ingest_sha("d" * 64)
        self.assertEqual(retired, ["art-stale"])

        state = self.store.state()
        by_ref = {source["source_ref"]: source for source in state["sources"]}
        self.assertEqual(by_ref["art-stale"]["status"], "superseded")
        self.assertEqual(by_ref["art-trusted"]["status"], "registered")
        self.assertEqual(state["summary"]["sources_registered"], 1)
        self.assertEqual(state["summary"]["sources_superseded"], 1)
        self.assertEqual(state["summary"]["approved"], 1)
        self.assertEqual(state["summary"]["approved_active"], 0)
        self.assertEqual(self.store.context(person_id="person-example")["count"], 0)
        self.assertTrue(
            self.store.context(person_id="person-example")["policy"]["active_sources_only"]
        )
        self.assertEqual(winner["status"], "registered")

        late_stale = self.store.register_source(
            source_kind="ingest_artifact",
            source_ref="art-late-stale",
            modality="image",
            content_sha256="d" * 64,
        )
        self.assertEqual(late_stale["status"], "registered")
        late_retired = self.store.reconcile_trusted_ingest_sha("d" * 64)
        self.assertEqual(late_retired, ["art-late-stale"])
        refreshed = self.store.state()
        late = next(x for x in refreshed["sources"] if x["source_ref"] == "art-late-stale")
        self.assertEqual(late["status"], "superseded")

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
