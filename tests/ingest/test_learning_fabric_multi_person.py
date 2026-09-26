import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from services.learning.msc_learning_store import LearningFabricStore


class LearningFabricMultiPersonTests(unittest.TestCase):
    def test_related_people_are_queryable_without_fake_primary_person(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = LearningFabricStore(Path(tmp) / "learning.sqlite3")
            source = store.register_source(
                source_kind="ingest_artifact",
                source_ref="art-1",
                modality="image",
                person_id=None,
                related_person_ids=["Thor", "Els"],
                content_sha256="a" * 64,
                metadata={"project": "Learning Thor"},
            )
            self.assertEqual(source["related_person_ids"], ["Els", "Thor"])
            observation = store.add_observation(
                source_id=source["source_id"],
                feature_type="channel_context",
                value={"channel": "direct_dm"},
                confidence=0.95,
                derivation_type="extracted",
                extractor="test",
                review_state="approved",
            )
            self.assertEqual(observation["review_state"], "approved")

            thor = store.context(person_id="Thor")
            els = store.context(person_id="Els")
            self.assertEqual(thor["count"], 1)
            self.assertEqual(els["count"], 1)
            self.assertEqual(thor["items"][0]["related_person_ids"], ["Els", "Thor"])


if __name__ == "__main__":
    unittest.main()
