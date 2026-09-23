import json
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from services.generation.msc_generation_store import GenerationStore  # noqa: E402


class GenerationFoundationTests(unittest.TestCase):
    def test_adult_mode_rejects_minor_unknown_age_and_unconsented_reference(self):
        with tempfile.TemporaryDirectory() as td:
            store = GenerationStore(Path(td) / "generation.sqlite3")
            common = dict(
                generator_kind="writing",
                prompt="adult fictional scene plan",
                adult_mode=True,
                person_ids=[],
                style={},
                context={"medical_included": False},
                created_by="owner-admin",
            )
            with self.assertRaises(ValueError):
                store.create_job(subjects=[], **common)
            with self.assertRaises(ValueError):
                store.create_job(subjects=[{"name": "Unknown", "identity_type": "fictional"}], **common)
            with self.assertRaises(ValueError):
                store.create_job(subjects=[{"name": "Minor", "identity_type": "fictional", "age": 17}], **common)
            with self.assertRaises(ValueError):
                store.create_job(subjects=[{
                    "name": "Adult Reference", "identity_type": "consenting_adult_reference",
                    "age": 30, "consent_asserted": False,
                }], **common)

            accepted = store.create_job(subjects=[{
                "name": "Fictional Adult", "identity_type": "fictional",
                "age": 25, "consent_asserted": False,
            }], **common)
            self.assertTrue(accepted["adult_mode"])
            self.assertEqual(accepted["status"], "review_required")
            self.assertIsNone(accepted["subjects"][0]["species"])

            furry = store.create_job(subjects=[{
                "name": "Anthro Adult", "identity_type": "fictional",
                "age": 28, "species": "wolf", "character_type": "anthro",
                "reference_artifact_ids": ["art-ref-1"],
            }], **common)
            self.assertEqual(furry["subjects"][0]["species"], "wolf")
            self.assertEqual(furry["subjects"][0]["character_type"], "anthro")
            self.assertEqual(furry["subjects"][0]["reference_artifact_ids"], ["art-ref-1"])

    def test_generation_job_rejects_medical_context_and_providerless_execution(self):
        with tempfile.TemporaryDirectory() as td:
            store = GenerationStore(Path(td) / "generation.sqlite3")
            with self.assertRaises(ValueError):
                store.create_job(
                    generator_kind="video", prompt="test", adult_mode=False, subjects=[],
                    person_ids=[], style={}, context={"medical_included": True},
                    created_by="owner-admin",
                )
            job = store.create_job(
                generator_kind="video", prompt="test", adult_mode=False, subjects=[],
                person_ids=[], style={}, context={"medical_included": False},
                created_by="owner-admin",
            )
            with self.assertRaises(ValueError):
                store.set_status(job["job_id"], "queued", "owner-admin")

    def test_generator_surface_contract_is_honest_about_provider_boundary(self):
        page = (REPO_ROOT / "apps/master-system/web/routes/master/generators/index.html").read_text(encoding="utf-8")
        contract = json.loads((REPO_ROOT / "apps/master-system/route-contracts/generators-route.json").read_text(encoding="utf-8"))
        self.assertIn('data-route="/master/generators"', page)
        self.assertIn("MSC bundles no model provider", page)
        self.assertIn("owner presses Execute", page)
        self.assertEqual(contract["status"], "implemented")
        self.assertIn("No model provider is bundled or silently invoked", contract["privacy_boundary"])
        self.assertEqual(contract["provider_contract"]["execute_api"], "POST /api/generation/jobs/<job_id>/execute")


if __name__ == "__main__":
    unittest.main()
