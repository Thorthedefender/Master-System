import json
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from services.medical.msc_medical_store import MedicalStore  # noqa: E402


class MedicalNodeFoundationTests(unittest.TestCase):
    def test_longitudinal_correction_attachment_and_access_history(self):
        with tempfile.TemporaryDirectory() as td:
            store = MedicalStore(Path(td) / "medical.sqlite3")
            first = store.add_event(
                person_id="person-example",
                event_type="medication",
                title="Medication record",
                data={"name": "Example", "dose": "source-recorded"},
                event_at="2026-01-01T10:00:00+00:00",
                source_kind="provider_record",
                source_ref="document:record-1",
                provider="Example Clinic",
                confidence=1.0,
                created_by="owner-admin",
            )
            attachment = store.add_attachment(
                first["event_id"],
                artifact_ref="art-medical-document",
                media_type="application/pdf",
                content_sha256="e" * 64,
                source_ref="ingest:art-medical-document",
                actor="owner-admin",
            )
            self.assertEqual(attachment["event_id"], first["event_id"])

            corrected = store.correct_event(
                first["event_id"],
                corrected_title="Corrected medication record",
                corrected_data={"name": "Example", "dose": "corrected-source-value"},
                actor="owner-admin",
                note="source record corrected",
            )
            self.assertEqual(corrected["original"]["status"], "corrected")
            self.assertEqual(corrected["correction"]["supersedes_id"], first["event_id"])

            grant = store.grant_access(
                subject_person_id="person-example",
                grantee_person_id="person-caregiver",
                scope="medical",
                permissions=["view", "add", "schedule"],
                provenance="owner-declared",
                actor="owner-admin",
            )
            self.assertEqual(grant["permissions"], ["add", "schedule", "view"])

            timeline = store.timeline("person-example")
            self.assertEqual(timeline["count"], 2)
            self.assertEqual(len(timeline["access_grants"]), 1)
            self.assertGreaterEqual(len(timeline["audit"]), 4)

            state = store.state()
            self.assertEqual(state["summary"]["events"], 2)
            self.assertEqual(state["summary"]["attachments"], 1)
            self.assertEqual(state["summary"]["access_grants"], 1)
            self.assertFalse(state["policy"]["diagnostic_engine"])
            self.assertTrue(state["policy"]["original_record_preserved"])

    def test_medical_surface_and_contract_are_explicit_about_boundaries(self):
        page = (REPO_ROOT / "apps/master-system/web/routes/master/medical/index.html").read_text(encoding="utf-8")
        contract = json.loads((REPO_ROOT / "apps/master-system/route-contracts/medical-route.json").read_text(encoding="utf-8"))
        self.assertIn('data-route="/master/medical"', page)
        self.assertIn("not a diagnostic engine", page.lower())
        self.assertEqual(contract["status"], "implemented")
        self.assertEqual(contract["runtime"]["store"], "services/medical/msc_medical_store.py")
        self.assertIn("Corrections append replacement events and preserve original records", contract["safety_boundary"])


if __name__ == "__main__":
    unittest.main()
