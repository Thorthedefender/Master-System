import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "ingest"))
from msc_ingest_store import IngestStore
from msc_ingest_review import IngestReview
from msc_ingest_review_control import authorize_job


class ReviewControlsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = IngestStore(Path(self.tmp.name) / "fixture.sqlite3")
        self.review = IngestReview(self.store, reconcile_existing=False)
        for job, digest in (("j", "a"), ("other", "b")):
            self.store.create_job(job_id=job, source_name="fixture", source_path="/fixture",
                                  source_sha256=digest*64, size_bytes=1, source_project=None)
            self.store.finish_job(job,status="STAGED",disposition="REVIEW_REQUIRED",summary={})

    def artifact(self, ident, *, job="j", domain="archive", disposition="REVIEW_REQUIRED"):
        self.store.add_artifact({"id": ident, "job_id": job, "relative_path": ident+".txt",
            "sha256": "c"*64, "size_bytes": 1, "media_type": "text/plain",
            "artifact_type": "project_artifact", "domain": domain, "confidence": .8,
            "proposed_route": "archive/project", "status": "STAGED", "disposition": disposition,
            "reason": "fixture", "metadata": {
                "classification_receipt": {"schema": "MSC-INGEST-CLASSIFICATION-1.1",
                                           "reason_code": "explicit_review_request"},
                "route_trace": {"schema": "MSC-INGEST-ROUTE-TRACE-1.0",
                                "observed_domain_codes": [], "routing_status": "resolved",
                                "format_condition": "not_verified"},
                "content_analysis": {"status": "profiled"}}})

    def test_preview_exact_and_read_only(self):
        self.artifact("a")
        self.artifact("b", domain="medical")
        self.artifact("c", job="other")
        self.artifact("d", disposition="QUARANTINE")
        items = [{"artifact_id": x, "action": "APPROVE"} for x in "abcd"]
        report = self.review.batch_preview("j", items)
        self.assertEqual((report["eligible"], report["excluded"]), (1, 3))
        self.assertFalse(report["writes_performed"])
        self.assertEqual(self.review.list_decisions("a"), [])

    def test_revision_idempotency_and_scope(self):
        self.artifact("a")
        revision = self.review.get_artifact("a")["review_revision"]
        item = {"artifact_id": "a", "action": "APPROVE", "confirm": True,
                "expected_revision": revision, "idempotency_key": "fixture-1"}
        result = self.review.batch_commit("j", [item])["items"][0]
        self.assertTrue(result["ok"])
        with self.store.connect() as conn:
            generation = conn.execute("SELECT generation FROM projection_outbox WHERE job_id='j'").fetchone()[0]
        repeat = self.review.batch_commit("j", [item])["items"][0]
        with self.store.connect() as conn:
            self.assertEqual(conn.execute("SELECT generation FROM projection_outbox WHERE job_id='j'").fetchone()[0], generation)
        self.assertTrue(repeat["decision"]["idempotent_replay"])
        self.assertEqual(result["decision"]["decision_id"], repeat["decision"]["decision_id"])
        self.assertEqual(len(self.review.list_decisions("a")), 1)
        conflict = self.review.batch_commit("j", [{**item, "action": "REJECT"}])["items"][0]
        self.assertFalse(conflict["ok"])
        self.assertFalse(self.review.batch_commit("other", [item])["items"][0]["ok"])
        self.artifact("b")
        old = self.review.get_artifact("b")["review_revision"]
        self.store.replace_artifact_metadata("b", {"fixture_change": True}, queue_projection=False)
        stale = self.review.batch_commit("j", [{**item, "artifact_id": "b", "expected_revision": old}])["items"][0]
        self.assertFalse(stale["ok"])
        self.assertIn("stale_review_revision", stale["error"])
        with self.assertRaises(ValueError):
            self.review.batch_commit("j", [{**item, "confirm": False}])

    def test_competing_decisions_are_serialized(self):
        self.artifact("a")
        revision = self.review.get_artifact("a")["review_revision"]
        barrier = Barrier(2)
        def decide(action):
            barrier.wait(timeout=5)
            try:
                return self.review.decide("a", action=action, expected_revision=revision,
                                          idempotency_key=action)
            except ValueError as exc:
                return str(exc)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(decide, ("APPROVE", "REJECT")))
        self.assertEqual(sum(isinstance(result, dict) for result in results), 1)
        self.assertIn("stale_review_revision", results)
        self.assertEqual(len(self.review.list_decisions("a")), 1)

    def test_cursor_ties_and_scope(self):
        for ident in ("c", "b", "a"):
            self.artifact(ident)
        with self.store.connect() as conn:
            conn.execute("UPDATE artifacts SET created_at='2026-01-01T00:00:00+00:00' WHERE job_id='j'")
        first = self.review.review_queue("j", limit=2)
        second = self.review.review_queue("j", limit=2, cursor=first["next_cursor"])
        self.assertEqual([x["artifact_id"] for x in first["items"]+second["items"]], ["a", "b", "c"])
        self.assertIsNone(second["next_cursor"])
        with self.assertRaises(ValueError):
            self.review.review_queue("other", cursor=first["next_cursor"])

    def test_owner_credential_and_job_scope(self):
        with patch.dict(os.environ, {"MSC_INGEST_BATCH_REVIEW_TOKEN": "x"*32,
                                    "MSC_INGEST_BATCH_REVIEW_JOB_IDS": "j"}, clear=False):
            authorize_job("Bearer " + "x"*32, "j")
            with self.assertRaises(PermissionError):
                authorize_job("Bearer " + "x"*32, "other")
            with self.assertRaises(PermissionError):
                authorize_job("Bearer wrong", "j")
        with patch.dict(os.environ, {"MSC_INGEST_BATCH_REVIEW_TOKEN": ""}, clear=False):
            with self.assertRaises(PermissionError):
                authorize_job("Bearer " + "x"*32, "j")


if __name__ == "__main__":
    unittest.main()
