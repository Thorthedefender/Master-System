import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_store import IngestStore
from msc_ingest_review import IngestReview
from msc_ingest_review_control import queue_page


class QueueRecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=IngestStore(Path(tmp.name)/"review.sqlite3")
        self.review=IngestReview(self.store,reconcile_existing=False)
        self.store.create_job(job_id="j",source_name="fixture",source_path="/fixture",
            source_sha256="a"*64,size_bytes=1,source_project=None)
        self.store.finish_job("j",status="STAGED",disposition="REVIEW_REQUIRED",summary={})

    def add(self,ident,domain="archive",lane="REVIEW_REQUIRED"):
        self.store.add_artifact({"id":ident,"job_id":"j","relative_path":ident+".txt",
            "sha256":"b"*64,"size_bytes":1,"media_type":"text/plain","artifact_type":"project_artifact",
            "domain":domain,"confidence":.7,"proposed_route":"calibration/candidates" if domain=="calibration" else "archive/project",
            "disposition":lane,"reason":"person attribution unresolved","status":"STAGED"})

    def test_filters_totals_and_bounded_detail(self):
        for i in range(120):
            self.add("fixture%03d"%i, lane="QUARANTINE" if i%2 else "REVIEW_REQUIRED")
        with self.store.connect() as c:
            c.execute("UPDATE artifacts SET created_at='2020-01-01T00:00:00+00:00'")
            statements=[]
            c.set_trace_callback(statements.append)
            page=queue_page(c,"j",limit=20,detail=True,filters={"status":"QUARANTINE","reason":"unresolved_attribution","domain":"archive","q":"fixture","min_age_seconds":1})
            c.set_trace_callback(None)
            self.assertEqual(len(statements),2)
            self.assertEqual(page["matched_total"],60)
            self.assertEqual(len(page["items"]),20)
            self.assertIn("workflow_stage",page["items"][0])
            self.assertNotIn("relative_path",page["items"][0])
        with self.assertRaises(ValueError):
            self.review.review_queue("j",cursor=page["next_cursor"],filters={"domain":"archive"})

    def test_priority_does_not_change_gate(self):
        self.add("a",lane="QUARANTINE")
        self.add("b")
        revision=self.review.get_artifact("b")["review_revision"]
        result=self.review.set_review_priority("j","b",priority=3,expected_revision=revision)
        self.assertEqual(result["disposition"],"REVIEW_REQUIRED")
        page=self.review.review_queue("j",filters={"sort":"priority"},limit=1)
        self.assertEqual(page["items"][0]["artifact_id"],"b")
        self.assertEqual(self.review.review_queue("j",filters={"sort":"priority"},cursor=page["next_cursor"])["items"][0]["artifact_id"],"a")
        self.assertEqual(self.review.get_artifact("a")["disposition"],"QUARANTINE")
        with self.assertRaises(ValueError):
            self.review.set_review_priority("j","b",priority=1,expected_revision=revision)

    def test_guided_reroute_preserves_quarantine(self):
        self.add("a",lane="QUARANTINE")
        preview=self.review.guided_reroute_preview("j","a","archive")
        self.assertFalse(preview["writes_performed"])
        result=self.review.guided_reroute("j","a","archive",None,expected_revision=preview["expected_revision"],idempotency_key="route",note="fixture")
        self.assertEqual(result["disposition"],"QUARANTINE")
        self.add("person")
        self.store.replace_artifact_people("person",[{"person_ref":"fixture","relationship_role":"subject"}])
        preview=self.review.guided_reroute_preview("j","person","knowledge")
        result=self.review.guided_reroute("j","person","knowledge",None,expected_revision=preview["expected_revision"],idempotency_key="unassigned",note="fixture")
        self.assertEqual(result["effective_route"],"knowledge/unassigned")
        self.assertIsNone(result["effective_person_ref"])
        self.add("b","calibration")
        with self.assertRaises(ValueError):
            self.review.guided_reroute_preview("j","b","archive")

    def test_reconsideration_preserves_rejection_and_is_idempotent(self):
        self.add("a")
        rejected=self.review.decide("a",action="REJECT")
        revision=self.review.get_artifact("a")["review_revision"]
        with self.assertRaises(ValueError):
            self.review.decide("a",action="APPROVE")
        result=self.review.reconsider("j","a",expected_revision=revision,idempotency_key="reopen",note="owner reconsidered")
        self.assertEqual(result["prior_rejection_decision_id"],rejected["decision_id"])
        self.assertEqual(result["disposition"],"QUARANTINE")
        self.assertEqual([d["action"] for d in self.review.list_decisions("a")],["RECONSIDER","REJECT"])
        self.assertTrue(self.review.reconsider("j","a",expected_revision=revision,idempotency_key="reopen",note="owner reconsidered")["idempotent_replay"])
        self.assertIsNone(self.review.promotion_for_artifact("a"))


if __name__=="__main__":
    unittest.main()
