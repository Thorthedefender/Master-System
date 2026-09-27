import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_review import IngestReview, normalize_route  # noqa: E402
from msc_ingest_store import IngestStore  # noqa: E402


class IngestReviewTests(unittest.TestCase):
    def _build_store(self, root: Path) -> tuple[IngestStore, IngestReview]:
        store = IngestStore(root / "ingest.sqlite3")
        store.create_job(
            job_id="ing_review_test",
            source_name="export.zip",
            source_path="/drop/export.zip",
            source_sha256="a" * 64,
            size_bytes=1024,
            source_project="Project-X",
        )
        store.add_artifact(
            {
                "id": "art_calibration",
                "job_id": "ing_review_test",
                "relative_path": "calibration/new.json",
                "sha256": "b" * 64,
                "size_bytes": 128,
                "media_type": "application/json",
                "artifact_type": "calibration_candidate",
                "domain": "calibration",
                "person_ref": "bob",
                "confidence": 0.95,
                "proposed_route": "calibration/candidates/bob/new.json",
                "disposition": "REVIEW_REQUIRED",
                "status": "STAGED",
                "staged_path": "/data/staged/ing_review_test/routes/calibration/candidates/bob/new.json",
                "reason": "calibration always requires review",
                "metadata": {},
            }
        )
        store.finish_job(
            "ing_review_test",
            status="STAGED",
            disposition="REVIEW_REQUIRED",
            summary={"authoritative_write_performed": False},
        )
        return store, IngestReview(store)

    def test_reroute_then_approve_builds_handoff_without_mutating_classifier_output(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-") as td:
            store, review = self._build_store(Path(td))

            reroute = review.decide(
                "art_calibration",
                action="reroute",
                route="people/bob/calibration/candidates/new.json",
                actor="control-center",
                note="person scope confirmed",
            )
            self.assertEqual(reroute["status"], "STAGED")
            self.assertEqual(reroute["disposition"], "REVIEW_REQUIRED")
            self.assertFalse(reroute["authoritative_write_performed"])

            artifact = review.get_artifact("art_calibration")
            self.assertEqual(
                artifact["proposed_route"],
                "calibration/candidates/bob/new.json",
            )
            self.assertEqual(
                artifact["effective_route"],
                "people/bob/calibration/candidates/new.json",
            )

            approval = review.decide(
                "art_calibration",
                action="approve",
                actor="control-center",
                note="approved as candidate only",
            )
            self.assertEqual(approval["status"], "APPROVED")
            self.assertEqual(
                approval["effective_route"],
                "people/bob/calibration/candidates/new.json",
            )

            job = store.get_job("ing_review_test")
            self.assertEqual(job["status"], "APPROVED")
            self.assertEqual(job["disposition"], "APPROVED_FOR_DOWNSTREAM_IMPORT")
            self.assertEqual(job["summary"]["staged_count"], 0)
            self.assertEqual(job["summary"]["approved_count"], 1)
            self.assertEqual(job["summary"]["review_required_count"], 0)

            ready = review.ready_for_promotion()
            self.assertEqual(len(ready), 1)
            envelope = ready[0]
            self.assertEqual(envelope["schema"], "MSC-INGEST-PROMOTION-ENVELOPE-1.0")
            self.assertEqual(envelope["mode"], "HANDOFF_ONLY")
            self.assertEqual(envelope["artifact_id"], "art_calibration")
            self.assertEqual(envelope["approval"]["effective_person_ref"], "bob")
            self.assertEqual(
                envelope["approval"]["effective_route"],
                "people/bob/calibration/candidates/new.json",
            )
            self.assertFalse(envelope["authoritative_write_performed"])

            events = store.list_events(job_id="ing_review_test")
            review_events = [e for e in events if e["event_type"] == "ARTIFACT_REVIEW_DECISION"]
            self.assertEqual(len(review_events), 2)

    def test_rejection_removes_artifact_from_ready_queue_and_is_terminal(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-") as td:
            _store, review = self._build_store(Path(td))
            review.decide("art_calibration", action="approve")
            self.assertEqual(len(review.ready_for_promotion()), 1)

            review.decide("art_calibration", action="reject", note="withdraw approval")
            self.assertEqual(review.ready_for_promotion(), [])

            with self.assertRaises(ValueError):
                review.decide("art_calibration", action="approve")

    def test_direct_promotion_lookup_resolves_artifact_beyond_bounded_queue(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-large-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            store.create_job(
                job_id="ing_review_large",
                source_name="large.zip",
                source_path="/drop/large.zip",
                source_sha256="f" * 64,
                size_bytes=501,
                source_project="Large-Project",
            )
            review = IngestReview(store)

            artifact_ids = [f"art_bulk_{i:06d}" for i in range(500)] + ["art_bulk_999999"]
            for i, artifact_id in enumerate(artifact_ids):
                store.add_artifact(
                    {
                        "id": artifact_id,
                        "job_id": "ing_review_large",
                        "relative_path": f"knowledge/{i:06d}.json",
                        "sha256": f"{i + 1:064x}"[-64:],
                        "size_bytes": 1,
                        "media_type": "application/json",
                        "artifact_type": "knowledge_artifact",
                        "domain": "knowledge",
                        "person_ref": "owner",
                        "confidence": 0.99,
                        "proposed_route": f"knowledge/owner/{i:06d}.json",
                        "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                        "status": "APPROVED",
                        "staged_path": f"/data/staged/ing_review_large/{i:06d}.json",
                        "reason": "bulk promotion lookup test",
                        "metadata": {},
                    }
                )

            with store.connect() as c:
                now = "2026-09-27T00:00:00+00:00"
                c.executemany(
                    """
                    INSERT INTO artifact_decisions(
                        decision_id, job_id, artifact_id, action, route,
                        person_ref, actor, note, created_at
                    ) VALUES (?, ?, ?, 'APPROVE', ?, 'owner', 'test', '', ?)
                    """,
                    [
                        (
                            f"dec_bulk_{i:06d}",
                            "ing_review_large",
                            artifact_id,
                            f"knowledge/owner/{i:06d}.json",
                            now,
                        )
                        for i, artifact_id in enumerate(artifact_ids)
                    ],
                )

            bounded = review.ready_for_promotion(limit=500)
            self.assertEqual(len(bounded), 500)
            self.assertNotIn(
                "art_bulk_999999",
                {item["artifact_id"] for item in bounded},
            )

            envelope = review.promotion_envelope("art_bulk_999999")
            self.assertIsNotNone(envelope)
            self.assertEqual(envelope["artifact_id"], "art_bulk_999999")
            self.assertEqual(envelope["source"]["project"], "Large-Project")
            self.assertEqual(
                envelope["approval"]["effective_route"],
                "knowledge/owner/000500.json",
            )

    def test_unsafe_reroute_is_rejected(self):
        self.assertEqual(normalize_route("people/alice/growth"), "people/alice/growth")
        with self.assertRaises(ValueError):
            normalize_route("../../somewhere")
        with self.assertRaises(ValueError):
            normalize_route("/absolute/path")


if __name__ == "__main__":
    unittest.main()
