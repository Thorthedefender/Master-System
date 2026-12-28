import hashlib
import json
import sqlite3
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_emergency_stop as e
from services.fabric import msc_autonomy_pause as p
from services.fabric import msc_autonomy_scheduler as s
from services.fabric import msc_autonomy_task_fairness as f
from tests import test_pr37_autonomy_attempts as fixtures

TOKEN="fixture-emergency-stop-"+"x"*32
class EmergencyStopTests(unittest.TestCase):
    setUp=fixtures.AttemptTests.setUp
    claim=fixtures.AttemptTests.claim
    start=fixtures.AttemptTests.start
    ack=fixtures.AttemptTests.ack
    release=fixtures.AttemptTests.release
    transition=fixtures.AttemptTests.transition
    def grant(self):
        old=p.load(self.con)
        g={"grant_id":"stop-one","operator":"operator-one","token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),
            "expected_revision":old["revision"],"expected_control_sha256":old["control_sha256"],
            "expires_at":(self.now+timedelta(seconds=5)).isoformat()}
        return g,{**self.e,e.ENV:json.dumps([g])}
    def engage(self,g,env,token=TOKEN,now=None):
        return e.engage(self.con,g["expected_revision"],g["expected_control_sha256"],token,now or self.now,environ=env)
    def test_authenticated_stop_and_idempotency(self):
        g,env=self.grant();r=self.engage(g,env)
        self.assertEqual(r["state"],"EMERGENCY_STOPPED")
        self.assertEqual(self.engage(g,env),r)
        self.assertNotIn(TOKEN,str(r))
        self.assertIsNone(f.inspect(self.con,self.now,environ=self.e)["selected"])
        with self.assertRaises(PermissionError):self.claim()
    def test_invalid_expired_and_revoked_grant_denied(self):
        g,env=self.grant()
        with self.assertRaises(PermissionError):self.engage(g,env,"z"*40)
        with self.assertRaises(PermissionError):self.engage(g,self.e)
        with self.assertRaises(PermissionError):self.engage(g,env,now=self.now+timedelta(seconds=5))
        self.assertEqual(p.load(self.con)["state"],"OPEN")
    def test_stale_grant_and_escalation(self):
        g,env=self.grant();p.pause(self.con,0,30,self.now)
        with self.assertRaises(PermissionError):self.engage(g,env)
        g,env=self.grant();self.assertEqual(self.engage(g,env)["revision"],2)
        self.assertEqual(p.drain(self.con,self.now)["control"]["state"],"EMERGENCY_STOPPED")
    def test_expiry_does_not_clear_latch_after_restart(self):
        g,env=self.grant();r=self.engage(g,env);self.con.commit()
        with sqlite3.connect(self.path) as peer:
            self.assertEqual(p.load(peer),r)
            with self.assertRaises(PermissionError):p.require_open(peer)
            peer.execute("BEGIN")
            later=self.now+timedelta(seconds=6)
            self.assertEqual(p.drain(peer,later)["control"]["state"],"EMERGENCY_STOPPED")
            with self.assertRaises(PermissionError):e.engage(peer,0,g["expected_control_sha256"],TOKEN,later,environ=env)
    def test_stop_after_reservation_blocks_start_and_allows_release(self):
        l=self.claim();g,env=self.grant();self.engage(g,env)
        with self.assertRaises(PermissionError):self.start(l)
        self.assertEqual(self.release(l)["state"],"QUEUED")
        self.assertEqual(p.drain(self.con,self.now)["drain_state"],"DRAINED_LOCAL")
    def test_inflight_uncertain_ack_is_not_suppressed(self):
        l=self.claim();a=self.start(l);g,env=self.grant();self.engage(g,env)
        self.assertEqual(p.drain(self.con,self.now)["drain_state"],"HELD_UNRESOLVED")
        self.ack(l,a,"dispatch_uncertain")
        self.assertEqual(p.drain(self.con,self.now)["drain_state"],"HELD_UNRESOLVED")
    def test_latch_write_failure_rolls_back_control_unit(self):
        g,env=self.grant()
        self.con.execute("CREATE TEMP TRIGGER reject_latch BEFORE INSERT ON cognitive_autonomy_emergency_latch BEGIN SELECT RAISE(ABORT,'latch failed'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.engage(g,env)
        self.assertEqual(p.load(self.con),p.genesis())
        self.assertTrue(self.con.in_transaction)
    def test_history_or_latch_deletion_fails_closed(self):
        g,env=self.grant();self.engage(g,env)
        self.con.execute("DELETE FROM cognitive_autonomy_emergency_latch")
        with self.assertRaises(ValueError):p.require_open(self.con)
    def test_history_deletion_leaves_independent_latch(self):
        g,env=self.grant();self.engage(g,env)
        self.con.execute("DELETE FROM cognitive_autonomy_admission_controls")
        with self.assertRaises(ValueError):p.require_open(self.con)
