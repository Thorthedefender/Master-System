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

    def test_candidate_only_manifest_calibration_can_auto_stage(self):
        result = classify_artifact(
            "Learning Thor/calibration-v2.json",
            hints={
                "domain": "calibration",
                "artifact_type": "calibration_candidate",
                "destination": "calibration/candidates/learning-thor",
                "candidate_only": True,
                "auto_stage": True,
            },
        )
        self.assertEqual(result.domain, "calibration")
        self.assertEqual(result.disposition, "AUTO_STAGE")
        self.assertTrue(result.proposed_route.startswith("calibration/candidates/"))

    def test_explicit_person_ref_preserves_authoritative_id_case(self):
        result = classify_artifact(
            "growth.json",
            hints={"domain": "growth", "person_ref": "Thor", "destination": "growth/Thor"},
        )
        self.assertEqual(result.person_ref, "Thor")

    def test_multimodal_media_auto_archives_while_semantic_decode_is_separate(self):
        for path, artifact_type in (
            ("people/alice/photo.jpg", "image_media"),
            ("people/alice/voice.m4a", "audio_media"),
            ("people/alice/clip.mp4", "video_media"),
        ):
            result = classify_artifact(path)
            self.assertEqual(result.domain, "multimodal")
            self.assertEqual(result.person_ref, "alice")
            self.assertEqual(result.artifact_type, artifact_type)
            self.assertEqual(result.disposition, "AUTO_STAGE")
            self.assertEqual(result.proposed_route, "archive/multimodal/alice")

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
