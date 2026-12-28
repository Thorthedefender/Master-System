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

    def test_learning_and_people_surfaces_are_not_placeholder_shells(self):
        people = (REPO_ROOT / "apps/master-system/web/routes/master/people/index.html").read_text(encoding="utf-8")
        learning = (REPO_ROOT / "apps/master-system/web/routes/master/learning/index.html").read_text(encoding="utf-8")
        self.assertIn("Human Identity + Self-Validation Fabric", people)
        self.assertIn('data-route="/master/learning"', learning)
        self.assertIn("semantic promotion reviewed", learning.lower())
        self.assertNotIn("page shell only", people.lower())
        self.assertNotIn("page shell only", learning.lower())


if __name__ == "__main__":
    unittest.main()
