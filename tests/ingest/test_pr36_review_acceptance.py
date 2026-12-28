import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_store import IngestStore
from msc_ingest_review import IngestReview
from msc_ingest_review_evidence import review_clearance_metrics


class ReviewAcceptanceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/"review.sqlite3"
        self.store=IngestStore(self.db)
        self.review=IngestReview(self.store,reconcile_existing=False)

    def job(self,ident,lane):
        self.store.create_job(job_id=ident,source_name="fixture",source_path="/fixture",
            source_sha256=(ident*64)[:64],size_bytes=1,source_project=None)
        self.store.add_artifact({"id":ident,"job_id":ident,"relative_path":"fixture.txt",
            "sha256":"a"*64,"size_bytes":1,"media_type":"text/plain","artifact_type":"project_artifact",
            "domain":"archive","confidence":.7,"proposed_route":"archive/project",
            "disposition":lane,"reason":"manifest requested review","status":"STAGED"})
        self.store.finish_job(ident,status="STAGED",disposition=lane,summary={})

    def test_checkpoint_restarts_after_fault(self):
        self.job("a","REVIEW_REQUIRED")
        self.job("b","REVIEW_REQUIRED")
        self.review.decide("a",action="APPROVE")
        self.store.start_review_reconciliation_pass()
        reconcile=self.store.reconcile_job
        def injected(ident):
            if ident=="b":
                raise RuntimeError("fixture interruption")
            return reconcile(ident)
        with patch.object(self.store,"reconcile_job",side_effect=injected):
            with self.assertRaises(RuntimeError):
                self.store.reconcile_jobs_checkpointed(limit=10)
        restarted=IngestStore(self.db)
        restarted.start_review_reconciliation_pass()
        result=restarted.reconcile_jobs_checkpointed(limit=10)
        self.assertEqual(result["reconciled"],1)
        self.assertTrue(result["complete"])
        self.assertEqual(len(IngestReview(restarted,reconcile_existing=False).list_decisions("a")),1)

    def test_clearance_excludes_non_review_and_legacy(self):
        for ident,lane in (("a","REVIEW_REQUIRED"),("b","REVIEW_REQUIRED"),("c","QUARANTINE"),("d","AUTO_STAGE")):
            self.job(ident,lane)
        self.review.decide("a",action="APPROVE")
        self.review.decide("b",action="REJECT")
        self.review.decide("c",action="APPROVE")
        self.review.decide("d",action="APPROVE")
        self.review.decide("a",action="APPROVE")
        with self.store.connect() as c:
            result=review_clearance_metrics(c)
        self.assertEqual(result["approved"],1)
        self.assertEqual(result["rejected"],1)
        self.assertEqual(result["approval_rate"],.5)
        self.assertEqual(result["excluded_not_active_review"],3)
        counts=self.store.queue_counts()
        self.assertEqual(counts["artifacts_active_review_required"],0)
        self.assertEqual(counts["artifacts_active_quarantine"],0)


if __name__=="__main__":
    unittest.main()
