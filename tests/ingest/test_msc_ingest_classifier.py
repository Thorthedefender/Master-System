import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_classifier import (classify_artifact, parse_manifest_bytes,
    read_classification_receipt, classification_reason_fields)  # noqa: E402
from msc_ingest_store import IngestStore
from msc_ingest_review import IngestReview
import tempfile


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
        self.assertEqual(result.disposition, "REVIEW_REQUIRED")

    def test_receipt_versions_and_legacy_fallback(self):
        legacy = {"schema": "MSC-INGEST-CLASSIFICATION-1.0", "reason": "original"}
        self.assertEqual(read_classification_receipt({"classification_receipt": legacy}), legacy)
        fields = classification_reason_fields({"classification_receipt": legacy},
            "person attribution unresolved", "REVIEW_REQUIRED")
        self.assertEqual(fields["classification_schema"], legacy["schema"])
        self.assertEqual(fields["reason_code_source"], "derived_current_row")
        self.assertEqual(fields["reason_code"], "unresolved_attribution")
        self.assertIsNone(read_classification_receipt({"classification_receipt": {"schema": "future"}}))
        self.assertIsNone(read_classification_receipt({"classification_receipt": {"schema": []}}))
        self.assertEqual(classification_reason_fields({}, "unknown", "QUARANTINE")["reason_code_source"], "derived_current_row")

    def test_reason_receipt_survives_store_and_job_serialization(self):
        classification = classify_artifact("calibration.json")
        receipt = classification.receipt()
        self.assertEqual(receipt["reason_code"], "protected_calibration")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ingest.sqlite3"
            store = IngestStore(path)
            store.create_job(job_id="j", source_name="fixture", source_path="/fixture",
                source_sha256="a"*64, size_bytes=1, source_project=None)
            store.add_artifact({"id": "a", "job_id": "j", "relative_path": "calibration.json",
                "sha256": "b"*64, "size_bytes": 1, **classification.to_dict(),
                "metadata": {"classification_receipt": receipt}})
            store.replace_artifact_metadata("a", {"classification_receipt": {"schema": "forged"},
                "new": True}, queue_projection=False)
            reopened = IngestStore(path)
            row = IngestReview(reopened, reconcile_existing=False).enrich_job(
                reopened.get_job("j"))["artifacts"][0]
            self.assertEqual(row["metadata"]["classification_receipt"], receipt)
            self.assertEqual(row["classification_schema"], "MSC-INGEST-CLASSIFICATION-1.1")
            self.assertEqual(row["reason_code"], "protected_calibration")
            self.assertEqual(row["reason_code_source"], "recorded_classification")
            self.assertTrue(row["metadata"]["new"])

    def test_manifest_schema_is_required(self):
        with self.assertRaises(ValueError):
            parse_manifest_bytes(b'{"schema":"WRONG"}')


if __name__ == "__main__":
    unittest.main()
