import sys
import tempfile
import unittest
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_store import IngestStore
from msc_ingest_review import IngestReview
from msc_ingest_classifier import classify_artifact, apply_format_guard
from msc_ingest_review_evidence import record_notification


class ReviewEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"review.sqlite3"
        self.store=IngestStore(self.db)
        self.review=IngestReview(self.store,reconcile_existing=False)
        self.store.create_job(job_id="j",source_name="fixture",source_path="/fixture",
            source_sha256="a"*64,size_bytes=1,source_project=None)
        self.store.add_artifact({"id":"private-id","job_id":"j","relative_path":"private-name.txt",
            "sha256":"b"*64,"size_bytes":1,"media_type":"text/plain","artifact_type":"unknown_artifact",
            "domain":"archive","confidence":.7,"proposed_route":"archive/project",
            "disposition":"REVIEW_REQUIRED","reason":"manifest requested review","status":"STAGED"})

    def test_export_redacted_and_read_only(self):
        with self.store.connect() as c:
            before=c.total_changes
            from msc_ingest_review_evidence import aggregate_export
            report=aggregate_export(c,"j")
            self.assertEqual(c.total_changes,before)
        self.assertEqual(report["active_total"],1)
        self.assertNotIn("private-",json.dumps(report))
        self.assertNotIn("manifest requested review",json.dumps(report))

    def test_notification_dedup_and_new_window(self):
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        with self.store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            first=record_notification(c,"j","private-id",now=now)
            same=record_notification(c,"j","private-id",now=now)
            next_day=record_notification(c,"j","private-id",now=now+timedelta(days=1))
            self.assertTrue(first["created"])
            self.assertFalse(same["created"])
            self.assertEqual(first["notification_id"],same["notification_id"])
            self.assertTrue(next_day["created"])
        self.review.decide("private-id",action="REJECT")
        with self.assertRaises(ValueError):
            self.review.notify_review("j","private-id")

    def test_versioned_action_audit_and_two_startups(self):
        decision=self.review.decide("private-id",action="REJECT",actor="fixture-owner")
        with self.store.connect() as c:
            raw=c.execute("SELECT detail_json FROM audit_events WHERE event_type='ARTIFACT_REVIEW_DECISION'").fetchone()[0]
            event=json.loads(raw)
            self.assertEqual(event["schema"],"MSC-INGEST-REVIEW-ACTION-1.0")
            self.assertEqual(event["outcome"],"committed")
            self.assertEqual(event["actor"],"fixture-owner")
            self.assertIn("review_revision",event)
            # Emulate pre-control additive schema; decisions remain in old ledger.
            for name in ("artifact","decision","people"):
                c.execute("DROP TRIGGER IF EXISTS ingest_review_"+name+"_revision")
            for name in ("revision","request","priority","notification","reconcile_checkpoint"):
                c.execute("DROP TABLE IF EXISTS ingest_review_"+name)
        for _ in range(2):
            store=IngestStore(self.db)
            review=IngestReview(store,reconcile_existing=False)
            self.assertEqual(review.list_decisions("private-id")[0]["decision_id"],decision["decision_id"])
            self.assertEqual(review.get_artifact("private-id")["status"],"REJECTED")
            with store.connect() as c:
                self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_classifier_corpus(self):
        cases=[
            ("people/fixture/growth.json",{},"AUTO_STAGE"),
            ("calibration.json",{},"REVIEW_REQUIRED"),
            ("financial.json",{},"REVIEW_REQUIRED"),
            ("medical.json",{},"REVIEW_REQUIRED"),
            ("calendar.json",{},"REVIEW_REQUIRED"),
            ("relational.json",{},"REVIEW_REQUIRED"),
            ("fixture.png",{},"REVIEW_REQUIRED"),
            ("opaque.bin",{},"QUARANTINE"),
            ("people/fixture/growth.json",{"require_review":True},"REVIEW_REQUIRED"),
            ("people/fixture/growth.json",{"destination":"unknown/path"},"REVIEW_REQUIRED"),
        ]
        for path,hints,expected in cases:
            with self.subTest(path=path,hints=hints):
                result=classify_artifact(path,hints=hints)
                self.assertEqual(result.disposition,expected)
                self.assertEqual(result.receipt(),json.loads(json.dumps(result.receipt())))
        guarded,_=apply_format_guard(classify_artifact("people/fixture/growth.json"),"people/fixture/growth.json",b"%PDF-")
        self.assertEqual(guarded.disposition,"REVIEW_REQUIRED")


if __name__=="__main__":
    unittest.main()
