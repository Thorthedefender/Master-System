import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from services.identity.msc_identity_store import HumanIdentityStore  # noqa: E402
from services.learning.msc_learning_store import LearningFabricStore  # noqa: E402


class IdentityLearningFoundationTests(unittest.TestCase):
    def test_self_correction_projects_without_erasing_source(self):
        with tempfile.TemporaryDirectory() as td:
            store = HumanIdentityStore(Path(td) / "identity.sqlite3")
            store.create_person("Example", "self", person_id="person-example")
            inferred = store.add_assertion(
                "person-example", "preference.response_style", "brief",
                "inferred", "learning-fabric", confidence=0.55,
            )
            reviewed = store.review_assertion(
                inferred["assertion_id"], "corrected", "person-example",
                corrected_value="detailed", note="first-person correction",
            )
            self.assertEqual(reviewed["assertion"]["review_state"], "corrected")
            self.assertEqual(reviewed["correction"]["evidence_class"], "self_corrected")
            profile = store.resolved_profile("person-example")
            self.assertEqual(profile["profile"]["preference.response_style"]["value"], "detailed")
            history = store.get_person("person-example")["assertions"]
            self.assertEqual(len(history), 2)

    def test_learning_context_excludes_unreviewed_model_output(self):
        with tempfile.TemporaryDirectory() as td:
            store = LearningFabricStore(Path(td) / "learning.sqlite3")
            source = store.register_source(
                source_kind="ingest_artifact", source_ref="art-1",
                modality="video", person_id="person-example",
                content_sha256="d" * 64,
                metadata={"model_required": True},
            )
            candidate = store.add_observation(
                source_id=source["source_id"],
                feature_type="video.motion.continuity",
                value={"candidate": "steady"},
                confidence=0.66,
                derivation_type="inferred",
                extractor="future-video-model",
            )
            self.assertEqual(store.context(person_id="person-example")["count"], 0)
            store.review_observation(candidate["observation_id"], "approved", "owner-admin")
            context = store.context(person_id="person-example")
            self.assertEqual(context["count"], 1)
            self.assertEqual(context["items"][0]["source_ref"], "art-1")

    def test_learning_sources_preserve_project_tier_role_and_related_people(self):
        with tempfile.TemporaryDirectory() as td:
            store = LearningFabricStore(Path(td) / "learning.sqlite3")
            source = store.register_source(
                source_kind="ingest_artifact",
                source_ref="art-corpus-1",
                modality="image",
                person_id="Thor",
                project_ref="learning-thor",
                evidence_tier="TIER_1",
                source_role="RAW_SCREENSHOT",
                related_person_ids=["Thor", "Els"],
                content_sha256="a" * 64,
                metadata={"decoder": {"status": "linked_prior_canonical_decode"}},
            )
            self.assertEqual(source["project_ref"], "learning-thor")
            self.assertEqual(source["evidence_tier"], "TIER_1")
            self.assertEqual(source["source_role"], "RAW_SCREENSHOT")
            self.assertEqual(
                {x["person_id"] for x in source["related_people"]},
                {"Thor", "Els"},
            )
            observation = store.add_observation(
                source_id=source["source_id"],
                feature_type="telegram.source_link",
                value={"verified": True},
                confidence=1.0,
                derivation_type="documented",
                extractor="msc-corpus-bridge",
            )
            store.review_observation(observation["observation_id"], "approved", "owner-admin")
            self.assertEqual(store.context(person_id="Els")["count"], 1)

    def test_learning_and_people_surfaces_are_not_placeholder_shells(self):
        people = (REPO_ROOT / "apps/master-system/web/routes/master/people/index.html").read_text(encoding="utf-8")
        learning = (REPO_ROOT / "apps/master-system/web/routes/master/learning/index.html").read_text(encoding="utf-8")
        self.assertIn("Human Identity + Self-Validation Fabric", people)
        self.assertIn('data-route="/master/learning"', learning)
        self.assertIn("candidate before authority", learning.lower())
        self.assertNotIn("page shell only", people.lower())
        self.assertNotIn("page shell only", learning.lower())


if __name__ == "__main__":
    unittest.main()
