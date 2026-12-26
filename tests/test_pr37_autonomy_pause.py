import sqlite3
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_pause as p
from services.fabric import msc_autonomy_scheduler as s
from services.fabric import msc_autonomy_task_fairness as f
from services.fabric import msc_autonomy_dispatch_uncertainty as u
from tests import test_pr37_autonomy_attempts as fixtures

class PauseTests(unittest.TestCase):
    setUp=fixtures.AttemptTests.setUp
    claim=fixtures.AttemptTests.claim
    start=fixtures.AttemptTests.start
    ack=fixtures.AttemptTests.ack
    release=fixtures.AttemptTests.release
    transition=fixtures.AttemptTests.transition
    def test_pause_blocks_claim_and_nomination(self):
        p.pause(self.con,0,30,self.now)
        self.assertIsNone(f.inspect(self.con,self.now,environ=self.e)["selected"])
        with self.assertRaises(PermissionError):self.claim()
        pin=s.schedule_row(self.con,self.task["schedule_id"])[0]
        with self.assertRaises(PermissionError):
            s.nominate(self.con,self.task["schedule_id"],1,pin["schedule_sha256"],self.now+timedelta(seconds=60),environ=self.e)
    def test_pause_blocks_start_after_claim(self):
        l=self.claim();p.pause(self.con,0,30,self.now)
        with self.assertRaises(PermissionError):self.start(l)
        self.assertEqual(self.release(l)["state"],"QUEUED")
        self.assertEqual(p.drain(self.con,self.now)["drain_state"],"DRAINED_LOCAL")
    def test_inflight_ack_and_release_can_drain(self):
        l=self.claim();a=self.start(l);p.pause(self.con,0,30,self.now)
        self.assertEqual(p.drain(self.con,self.now)["drain_state"],"DRAINING")
        self.ack(l,a);self.release(l)
        self.assertEqual(p.drain(self.con,self.now)["drain_state"],"DRAINED_LOCAL")
        with self.assertRaises(PermissionError):self.claim()
    def test_deadline_holds_unresolved_without_resume(self):
        l=self.claim();a=self.start(l);p.pause(self.con,0,1,self.now)
        status=p.drain(self.con,self.now+timedelta(seconds=1))
        self.assertEqual(status["drain_state"],"HELD_UNRESOLVED")
        self.assertEqual(status["entries"][0]["pending_attempt_ids"],[a["attempt_id"]])
        self.assertFalse(status["automatic_resume"])
    def test_pause_persists_restart(self):
        r=p.pause(self.con,0,0,self.now);self.con.commit()
        with sqlite3.connect(self.path) as peer:
            self.assertEqual(p.load(peer),r)
            with self.assertRaises(PermissionError):p.require_open(peer)
    def test_corrupt_history_denies_admission(self):
        p.pause(self.con,0,1,self.now)
        self.con.execute("UPDATE cognitive_autonomy_admission_controls SET receipt_json='{}'")
        with self.assertRaises(ValueError):p.require_open(self.con)
    def test_invalid_duration_and_stale_revision(self):
        for duration in (True,-1,61):
            with self.assertRaises(ValueError):p.pause(self.con,0,duration,self.now)
        with self.assertRaises(PermissionError):p.pause(self.con,1,1,self.now)
    def test_held_task_cannot_revalidate_while_paused(self):
        h=self.transition("HELD","review_hold");p.pause(self.con,0,30,self.now)
        with self.assertRaises(PermissionError):self.transition("QUEUED","review_revalidated",h)
    def test_retained_uncertainty_prevents_false_drain(self):
        l=self.claim();u.report(self.con,l['task']['task_id'],l['lease']['generation'],'review-one',l['token'],'transport_timeout',self.now)
        self.con.execute('DELETE FROM cognitive_autonomy_dispatch_holds')
        self.con.execute('DELETE FROM cognitive_autonomy_conflict_locks')
        p.pause(self.con,0,0,self.now)
        status=p.drain(self.con,self.now)
        self.assertEqual(status['drain_state'],'HELD_UNRESOLVED')
        self.assertTrue(status['entries'][0]['uncertainty_event_sha256'])
    def test_missing_cancelled_attempt_prevents_false_drained_status(self):
        l=self.claim();a=self.start(l)
        self.transition("CANCELLED","operator_cancelled",l["task"])
        p.pause(self.con,0,1,self.now)
        self.con.execute("DELETE FROM cognitive_autonomy_attempts WHERE attempt_id=?",(a["attempt_id"],))
        with self.assertRaises(ValueError):p.drain(self.con,self.now)

    def test_corrupt_pause_insert_rolls_back_control(self):
        self.con.execute("CREATE TRIGGER corrupt_pause AFTER INSERT ON cognitive_autonomy_admission_controls BEGIN UPDATE cognitive_autonomy_admission_controls SET receipt_json='{}'; END")
        with self.assertRaises(ValueError):p.pause(self.con,0,30,self.now)
        self.assertEqual(p.load(self.con),p.genesis())
        self.assertTrue(self.con.in_transaction)

    def test_orphan_event_prevents_false_drained_status(self):
        self.con.commit()
        self.con.execute("PRAGMA foreign_keys=OFF")
        self.con.execute("BEGIN IMMEDIATE")
        self.con.execute("INSERT INTO cognitive_autonomy_task_events VALUES(?,?,?)",("0"*64,1,"{}"))
        p.pause(self.con,0,0,self.now)
        result=p.drain(self.con,self.now)
        self.assertEqual(result["drain_state"],"HELD_UNRESOLVED")
        self.assertIn("cognitive_autonomy_task_events",result["orphan_evidence_tables"])
