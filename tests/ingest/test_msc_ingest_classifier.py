import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_classifier import classify_artifact, parse_manifest_bytes  # noqa: E402


class IngestClassifierTests(unittest.TestCase):
    def test_growth_for_explicit_person_can_auto_stage(self):
        result = classify_artifact("people/alice/Daily_Growth_Tracker.json")
        self.assertEqual(result.domain, "growth")
        self.assertEqual(result.person_ref, "alice")
        self.assertEqual(result.disposition, "AUTO_STAGE")

    def test_growth_without_person_requires_review(self):
        result = classify_artifact("Daily_Growth_Tracker.json")
        self.assertEqual(result.domain, "growth")
        self.assertIsNone(result.person_ref)
        self.assertEqual(result.disposition, "REVIEW_REQUIRED")

    def test_calibration_never_auto_promotes(self):
        result = classify_artifact("people/alice/calibration-v2.json")
        self.assertEqual(result.domain, "calibration")
        self.assertEqual(result.person_ref, "alice")
        self.assertEqual(result.disposition, "REVIEW_REQUIRED")
        self.assertEqual(result.proposed_route, "calibration/candidates")

    def test_multimodal_media_is_review_gated_not_quarantined(self):
        for path, artifact_type in (
            ("people/alice/photo.jpg", "image_media"),
            ("people/alice/voice.m4a", "audio_media"),
            ("people/alice/clip.mp4", "video_media"),
        ):
            result = classify_artifact(path)
            self.assertEqual(result.domain, "multimodal")
            self.assertEqual(result.person_ref, "alice")
            self.assertEqual(result.artifact_type, artifact_type)
            self.assertEqual(result.disposition, "REVIEW_REQUIRED")
            self.assertEqual(result.proposed_route, "multimodal/alice")

    def test_native_node_domains_route_to_review_candidates(self):
        cases = (
            ("people/alice/bank_statement_2026.csv", "financial"),
            ("people/alice/medical/lab_result.json", "medical"),
            ("people/alice/calendar/appointments.json", "calendar"),
            ("people/alice/relationship/conversation_export.json", "relational"),
        )
        for path, domain in cases:
            with self.subTest(path=path):
                result = classify_artifact(path)
                self.assertEqual(result.domain, domain)
                self.assertEqual(result.person_ref, "alice")
                self.assertEqual(result.artifact_type, f"{domain}_candidate")
                self.assertEqual(result.disposition, "REVIEW_REQUIRED")
                self.assertEqual(
                    result.proposed_route,
                    f"{domain}/candidates/alice",
                )

    def test_native_candidate_domains_remain_review_gated_when_manifest_explicit(self):
        result = classify_artifact(
            "import.json",
            hints={
                "domain": "financial",
                "person_ref": "alice",
                "destination": "financial/candidates/alice",
            },
        )
        self.assertEqual(result.domain, "financial")
        self.assertEqual(result.disposition, "REVIEW_REQUIRED")

    def test_unclassified_artifact_quarantines(self):
        result = classify_artifact("mystery.bin")
        self.assertEqual(result.domain, "unclassified")
        self.assertEqual(result.disposition, "QUARANTINE")

    def test_manifest_can_supply_explicit_route(self):
        result = classify_artifact(
            "export.json",
            hints={
                "domain": "growth",
                "person_ref": "bob",
                "destination": "growth/bob/imports",
            },
        )
        self.assertEqual(result.domain, "growth")
        self.assertEqual(result.person_ref, "bob")
        self.assertEqual(result.proposed_route, "growth/bob/imports")
        self.assertEqual(result.disposition, "AUTO_STAGE")

    def test_manifest_schema_is_required(self):
        with self.assertRaises(ValueError):
            parse_manifest_bytes(b'{"schema":"WRONG"}')


if __name__ == "__main__":
    unittest.main()
