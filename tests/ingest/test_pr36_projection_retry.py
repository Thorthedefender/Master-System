"""Synthetic clock-controlled retry policy tests; no network or live state."""
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_projection_retry import (
    install_retry_controls, claim, begin_dispatch, acknowledge, backoff_seconds,
    http_reason, TRANSIENT, cancel, dead_letter_inventory, replay_snapshot,
    replay_commit, fingerprint, utc,
)


class ProjectionRetryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"fixture.sqlite3"
        self.now=datetime(2026,1,1,tzinfo=timezone.utc)
        with self.connect() as c:
            c.executescript("""
                CREATE TABLE jobs(id TEXT PRIMARY KEY,status TEXT,source_sha256 TEXT);
                CREATE TABLE projection_outbox(job_id TEXT PRIMARY KEY,generation INTEGER,reason TEXT,
                    status TEXT,attempts INTEGER,max_attempts INTEGER,next_attempt_at TEXT,last_error TEXT,
                    created_at TEXT,updated_at TEXT,delivered_at TEXT);
                CREATE TABLE artifacts(id TEXT PRIMARY KEY,job_id TEXT,status TEXT,disposition TEXT,
                    sha256 TEXT,size_bytes INTEGER,staged_path TEXT);
                CREATE TABLE artifact_workflow(artifact_id TEXT PRIMARY KEY,job_id TEXT,stage TEXT,work_state TEXT,
                    blocked_reason TEXT,last_error TEXT,updated_at TEXT,completed_at TEXT,retired_at TEXT);
                CREATE TABLE ingest_review_revision(artifact_id TEXT PRIMARY KEY,revision INTEGER);
                CREATE TABLE ingest_source_integrity_hold(artifact_id TEXT PRIMARY KEY);
                CREATE TABLE ingest_operator_hold(artifact_id TEXT PRIMARY KEY);
                CREATE TABLE audit_events(job_id TEXT,artifact_id TEXT,event_type TEXT,detail_json TEXT,created_at TEXT);
                INSERT INTO jobs VALUES('j','STAGED','fixture-sha');
                INSERT INTO artifacts VALUES('a','j','APPROVED','APPROVED_FOR_DOWNSTREAM_IMPORT','fixture-sha',1,'/fixture');
                INSERT INTO artifacts VALUES('policy','j','STAGED','QUARANTINE','fixture-sha',1,'/fixture-policy');
                INSERT INTO artifact_workflow VALUES('a','j','ready_for_projection','active','','','',NULL,NULL);
                INSERT INTO artifact_workflow VALUES('policy','j','owner_review','review','','','',NULL,NULL);
            """)
            install_retry_controls(c)
            c.execute("INSERT INTO projection_outbox VALUES('j',1,'fixture','pending',0,2,?,'',?,?,NULL)",
                      (utc(self.now),utc(self.now),utc(self.now)))

    def connect(self):
        c=sqlite3.connect(self.db)
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return c

    def reserve(self,now=None):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return claim(c,"j",now=now or self.now)

    def send(self,item,now=None):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return begin_dispatch(c,"j",item["generation"],item["lease_token"],now=now or self.now)

    def ack(self,item,code,now=None):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return acknowledge(c,"j",item["generation"],item["lease_token"],
                               ok=code=="delivered",reason_code=code,now=now or self.now)

    def test_typed_reason_and_jitter_ceiling(self):
        self.assertEqual(http_reason(403),"unauthorized")
        self.assertEqual(http_reason(429),"http_429")
        self.assertNotIn(http_reason(504),TRANSIENT)
        self.assertNotIn("unknown_delivery_outcome",TRANSIENT)
        for attempt in range(1,100):
            delay=backoff_seconds(attempt,"fixture")
            base=min(240,2**min(attempt,8))
            self.assertGreaterEqual(delay,base)
            self.assertLessEqual(delay,min(300,base+base//4))
            self.assertEqual(delay,backoff_seconds(attempt,"fixture"))

    def test_budget_survives_reconnect_and_exhaustion(self):
        first=self.reserve()
        self.assertIsNone(self.reserve())
        self.assertTrue(self.send(first))
        result=self.ack(first,"http_429")
        self.assertEqual(result["attempts"],1)
        self.assertIsNone(self.reserve())
        due=datetime.fromisoformat(result["next_attempt_at"])
        second=self.reserve(due)
        self.assertEqual(second["attempts"],2)
        self.assertTrue(self.send(second,due))
        stopped=self.ack(second,"http_429",due)
        self.assertEqual(stopped["status"],"dead_letter")
        with self.connect() as c:
            self.assertEqual(dead_letter_inventory(c,"j")["items"][0]["attempts"],2)
            self.assertEqual(c.execute("SELECT work_state FROM artifact_workflow WHERE artifact_id='policy'").fetchone()[0],"review")

    def test_unsent_expiry_reclaim_and_stale_token(self):
        first=self.reserve()
        expired=self.now+timedelta(seconds=121)
        second=self.reserve(expired)
        self.assertIsNotNone(second)
        self.assertNotEqual(first["lease_token"],second["lease_token"])
        self.assertFalse(self.send(first,expired))
        self.assertTrue(self.ack(first,"delivered",expired)["acknowledgement_ignored"])
        self.assertTrue(self.send(second,expired))
        self.assertEqual(self.ack(second,"delivered",expired)["status"],"delivered")

    def test_dispatched_expiry_stops_unknown_outcome(self):
        first=self.reserve()
        self.assertTrue(self.send(first))
        self.assertIsNone(self.reserve(self.now+timedelta(seconds=121)))
        with self.connect() as c:
            self.assertEqual(dead_letter_inventory(c,"j")["items"][0]["reason_code"],"unknown_delivery_outcome")
            with self.assertRaisesRegex(ValueError,"failure_requires_separate_reconciliation"):
                replay_snapshot(c,"j",1)

    def test_cancel_is_idempotent_and_fenced(self):
        first=self.reserve()
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            receipt=cancel(c,"j",1,"cancel-1",now=self.now)
            replay=cancel(c,"j",1,"cancel-1",now=self.now)
            self.assertFalse(receipt["in_flight_delivery_may_complete"])
            self.assertTrue(replay["idempotent_replay"])
            with self.assertRaisesRegex(ValueError,"operation_key_conflict"):
                cancel(c,"j",2,"cancel-1",now=self.now)
        self.assertFalse(self.send(first))
        self.assertIsNone(self.reserve())

    def test_authorized_replay_preserves_failure_and_checks_revision(self):
        first=self.reserve()
        self.assertTrue(self.send(first))
        with self.connect() as c:
            c.execute("UPDATE projection_outbox SET max_attempts=1 WHERE job_id='j'")
        self.assertEqual(self.ack(first,"http_429")["status"],"dead_letter")
        with self.connect() as c:
            old=fingerprint(replay_snapshot(c,"j",1))
            c.execute("INSERT INTO ingest_review_revision VALUES('a',1)")
            with self.assertRaisesRegex(ValueError,"stale_replay_preview"):
                replay_commit(c,"j",1,"replay-1",old,now=self.now)
            token=fingerprint(replay_snapshot(c,"j",1))
            receipt=replay_commit(c,"j",1,"replay-1",token,now=self.now)
            replay=replay_commit(c,"j",1,"replay-1",token,now=self.now)
            self.assertEqual(receipt["generation"],2)
            self.assertTrue(replay["idempotent_replay"])
            self.assertEqual(dead_letter_inventory(c,"j")["items"][0]["generation"],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM ingest_projection_owner_request").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT work_state FROM artifact_workflow WHERE artifact_id='policy'").fetchone()[0],"review")


if __name__=="__main__":
    unittest.main()
