import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_auto import auto_resolve_job  # noqa: E402
from msc_ingest_review import IngestReview  # noqa: E402
from msc_ingest_store import IngestStore  # noqa: E402


class IngestAutoResolutionTests(unittest.TestCase):
    def setUp(self):
        self.saved = {}
        for name in (
            "MSC_INGEST_PERSON_STORE_URL",
            "MSC_INGEST_GROWTH_URL",
            "MSC_INGEST_KNOWLEDGE_URL",
            "MSC_INGEST_CALIBRATION_CANDIDATE_URL",
            "MSC_INGEST_FINANCIAL_CANDIDATE_URL",
            "MSC_INGEST_MEDICAL_CANDIDATE_URL",
            "MSC_INGEST_CALENDAR_CANDIDATE_URL",
            "MSC_INGEST_RELATIONAL_CANDIDATE_URL",
            "MSC_INGEST_ARCHIVE_URL",
        ):
            self.saved[name] = os.environ.pop(name, None)

    def tearDown(self):
        for name, value in self.saved.items():
            if value is not None:
                os.environ[name] = value
            else:
                os.environ.pop(name, None)

    def _artifact(self, artifact_id, disposition, domain="growth", person="alice"):
        return {
            "id": artifact_id,
            "job_id": "ing_auto_test",
            "relative_path": f"{artifact_id}.json",
            "sha256": artifact_id[-1] * 64,
            "size_bytes": 12,
            "media_type": "application/json",
            "artifact_type": "growth_data",
            "domain": domain,
            "person_ref": person,
            "confidence": 0.95,
            "proposed_route": f"{domain}/{person or 'unassigned'}",
            "disposition": disposition,
            "status": "STAGED",
            "staged_path": f"/tmp/{artifact_id}.json",
            "reason": "test",
            "metadata": {},
        }

    def test_auto_stage_is_approved_without_owner_click(self):
        with tempfile.TemporaryDirectory(prefix="msc-auto-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            store.create_job(
                job_id="ing_auto_test",
                source_name="growth.json",
                source_path="/drop/growth.json",
                source_sha256="a" * 64,
                size_bytes=12,
                source_project="Project-X",
            )
            store.add_artifact(self._artifact("art_auto_a", "AUTO_STAGE"))
            store.finish_job(
                "ing_auto_test",
                status="STAGED",
                disposition="AUTO_STAGE",
                summary={"authoritative_write_performed": False},
            )

            result = auto_resolve_job(store, "ing_auto_test")
            self.assertEqual(result["approved"], ["art_auto_a"])
            self.assertEqual(result["delivered"], [])
            self.assertTrue(result["blocked"])
            self.assertEqual(result["handoff"]["status"], "BLOCKED")
            self.assertEqual(result["handoff"]["blocked_count"], 1)

            artifact = IngestReview(store, reconcile_existing=False).get_artifact("art_auto_a")
            self.assertEqual(artifact["status"], "APPROVED")
            self.assertEqual(artifact["latest_decision"]["actor"], "msc-auto-router")

            job = store.get_job("ing_auto_test")
            self.assertEqual(job["status"], "APPROVED")
            self.assertEqual(job["disposition"], "APPROVED_FOR_DOWNSTREAM_IMPORT")
            self.assertEqual(job["summary"]["handoff"]["status"], "BLOCKED")
            self.assertEqual(job["summary"]["handoff"]["delivered_count"], 0)


    def test_auto_resolution_uses_direct_promotion_lookup_not_ready_queue_scan(self):
        with tempfile.TemporaryDirectory(prefix="msc-auto-direct-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            store.create_job(
                job_id="ing_auto_test",
                source_name="growth.json",
                source_path="/drop/growth.json",
                source_sha256="e" * 64,
                size_bytes=12,
                source_project="Project-X",
            )
            store.add_artifact(
                self._artifact("art_auto_direct", "AUTO_STAGE")
            )
            store.finish_job(
                "ing_auto_test",
                status="STAGED",
                disposition="AUTO_STAGE",
                summary={"authoritative_write_performed": False},
            )

            with patch(
                "msc_ingest_auto.IngestReview.ready_for_promotion",
                side_effect=AssertionError(
                    "specific auto-resolution must not scan ready queue"
                ),
            ):
                result = auto_resolve_job(store, "ing_auto_test")

            self.assertEqual(result["approved"], ["art_auto_direct"])
            self.assertEqual(result["eligible"], ["art_auto_direct"])
            self.assertTrue(result["blocked"])
            self.assertNotEqual(
                result["blocked"][0]["reason"],
                "promotion_envelope_missing",
            )

    def test_previously_auto_approved_artifact_retries_delivery_without_new_decision(self):
        with tempfile.TemporaryDirectory(prefix="msc-auto-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            staged = Path(td) / "art_auto_retry.json"
            staged.write_text('{"ok": true}', encoding="utf-8")
            artifact = self._artifact("art_auto_c", "AUTO_STAGE")
            artifact["staged_path"] = str(staged)
            artifact["size_bytes"] = staged.stat().st_size

            store.create_job(
                job_id="ing_auto_test",
                source_name="growth.json",
                source_path="/drop/growth.json",
                source_sha256="c" * 64,
                size_bytes=artifact["size_bytes"],
                source_project="Project-X",
            )
            store.add_artifact(artifact)
            store.finish_job(
                "ing_auto_test",
                status="STAGED",
                disposition="AUTO_STAGE",
                summary={"authoritative_write_performed": False},
            )

            first = auto_resolve_job(store, "ing_auto_test")
            self.assertEqual(first["approved"], ["art_auto_c"])
            self.assertEqual(first["delivered"], [])
            self.assertEqual(first["handoff"]["status"], "BLOCKED")

            decisions_before = IngestReview(
                store,
                reconcile_existing=False,
            ).list_decisions("art_auto_c")
            self.assertEqual(len(decisions_before), 1)
            self.assertEqual(decisions_before[0]["actor"], "msc-auto-router")

            os.environ["MSC_INGEST_GROWTH_URL"] = "http://example.invalid/ingest/growth-engine"

            class FakeDelivery:
                def __init__(self, _store):
                    self.store = _store

                def adapter_status(self):
                    return [{
                        "adapter_id": "growth-engine",
                        "configured": True,
                    }]

                def is_delivered(self, _envelope):
                    return False

                def validate(self, _envelope):
                    return {
                        "ok": True,
                        "adapter": {"adapter_id": "growth-engine"},
                        "problems": [],
                    }

                def dispatch(self, _envelope):
                    return {
                        "ok": True,
                        "deduplicated": False,
                        "delivery": {"status": "DELIVERED", "receipt_id": "receipt-retry"},
                    }

            with patch("msc_ingest_auto.IngestDelivery", FakeDelivery):
                second = auto_resolve_job(store, "ing_auto_test")

            self.assertEqual(second["approved"], [])
            self.assertEqual(second["retried"], ["art_auto_c"])
            self.assertEqual(second["eligible"], ["art_auto_c"])
            self.assertEqual(second["delivered"], ["art_auto_c"])
            self.assertEqual(second["blocked"], [])
            self.assertEqual(second["handoff"]["status"], "DELIVERED")
            self.assertEqual(second["handoff"]["auto_retry_count"], 1)

            decisions_after = IngestReview(
                store,
                reconcile_existing=False,
            ).list_decisions("art_auto_c")
            self.assertEqual(len(decisions_after), 1)
            self.assertEqual(
                decisions_after[0]["decision_id"],
                decisions_before[0]["decision_id"],
            )

            job = store.get_job("ing_auto_test")
            self.assertEqual(job["summary"]["handoff"]["status"], "DELIVERED")
            self.assertEqual(job["summary"]["handoff"]["delivered_count"], 1)

    def test_concurrent_auto_handoff_is_in_progress_not_blocked(self):
        with tempfile.TemporaryDirectory(prefix="msc-auto-progress-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            store.create_job(
                job_id="ing_auto_test",
                source_name="growth.json",
                source_path="/drop/growth.json",
                source_sha256="d" * 64,
                size_bytes=12,
                source_project="Project-X",
            )
            store.add_artifact(
                self._artifact("art_auto_progress", "AUTO_STAGE")
            )
            store.finish_job(
                "ing_auto_test",
                status="STAGED",
                disposition="AUTO_STAGE",
                summary={"authoritative_write_performed": False},
            )
            first = auto_resolve_job(store, "ing_auto_test")
            self.assertEqual(first["handoff"]["status"], "BLOCKED")

            class DeferredDelivery:
                def __init__(self, _store):
                    self.store = _store

                def adapter_status(self):
                    return [{
                        "adapter_id": "growth-engine",
                        "configured": True,
                    }]

                def is_delivered(self, _envelope):
                    return False

                def validate(self, _envelope):
                    return {
                        "ok": True,
                        "adapter": {"adapter_id": "growth-engine"},
                        "problems": [],
                    }

                def dispatch(self, _envelope):
                    return {
                        "ok": False,
                        "deferred": True,
                        "retryable": True,
                        "error": "delivery already in progress for this approval",
                    }

            with patch("msc_ingest_auto.IngestDelivery", DeferredDelivery):
                second = auto_resolve_job(store, "ing_auto_test")

            self.assertEqual(second["in_progress"], ["art_auto_progress"])
            self.assertEqual(second["blocked"], [])
            self.assertEqual(second["handoff"]["status"], "IN_PROGRESS")
            self.assertEqual(second["handoff"]["in_progress_count"], 1)
            self.assertEqual(second["handoff"]["blocked_count"], 0)

    def test_review_required_is_left_for_owner(self):
        with tempfile.TemporaryDirectory(prefix="msc-auto-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            store.create_job(
                job_id="ing_auto_test",
                source_name="unknown.jpg",
                source_path="/drop/unknown.jpg",
                source_sha256="b" * 64,
                size_bytes=12,
                source_project=None,
            )
            store.add_artifact(self._artifact("art_auto_b", "REVIEW_REQUIRED", domain="multimodal", person=None))
            store.finish_job(
                "ing_auto_test",
                status="STAGED",
                disposition="REVIEW_REQUIRED",
                summary={"authoritative_write_performed": False},
            )

            result = auto_resolve_job(store, "ing_auto_test")
            self.assertEqual(result["approved"], [])
            self.assertEqual(result["skipped"], ["art_auto_b"])
            artifact = IngestReview(store, reconcile_existing=False).get_artifact("art_auto_b")
            self.assertEqual(artifact["status"], "STAGED")
            self.assertIsNone(artifact["latest_decision"])


if __name__ == "__main__":
    unittest.main()
