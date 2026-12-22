import sqlite3
import json
from unittest.mock import patch
from services.fabric.msc_goal_normalization import digest
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_retry_classification as r
from services.fabric import msc_autonomy_attempts as a
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_dispatch_uncertainty as u
from tests import test_pr37_autonomy_attempts as fixtures

class RetryClassificationTests(unittest.TestCase):
    setUp=fixtures.AttemptTests.setUp
    claim=fixtures.AttemptTests.claim
    start=fixtures.AttemptTests.start
    ack=fixtures.AttemptTests.ack
    release=fixtures.AttemptTests.release
    transition=fixtures.AttemptTests.transition
    def report(self,lease,start,code,now=None,environ=None):
        return r.record(self.con,lease["task"]["task_id"],lease["lease"]["generation"],"review-one",lease["token"],
            start["receipt_sha256"],code,now or self.now,environ=self.e if environ is None else environ)
    def test_transient_is_local_candidate_only(self):
        l=self.claim();p=self.start(l);x=self.report(l,p,"local_store_busy")
        self.assertEqual(x["disposition"],"LOCAL_TRANSIENT");self.assertTrue(x["local_retry_candidate"])
        self.assertFalse(x["external_retry_allowed"]);self.assertFalse(x["execution_allowed"])
        self.assertEqual(self.report(l,p,"local_store_busy"),x)
        q=self.release(l)
        with self.assertRaises(PermissionError):self.claim(q)
    def test_permission_denial_even_after_revocation_holds(self):
        l=self.claim();p=self.start(l);x=self.report(l,p,"permission_denied",environ={})
        self.assertEqual(x["disposition"],"PERMANENT_HOLD")
        task=t.load(self.con,p["task_id"])
        self.assertEqual(task["state"],"HELD")
        with self.assertRaises(PermissionError):self.transition("QUEUED","review_revalidated",task)
        with self.assertRaises(PermissionError):t.require_no_pending_attempt(self.con,task["schedule_id"])
    def test_unknown_and_transport_are_not_transient(self):
        l=self.claim();p=self.start(l);x=self.report(l,p,"arbitrary exception message")
        self.assertEqual(x["code"],"unknown_failure");self.assertEqual(x["disposition"],"RECONCILE")
        self.assertNotIn("arbitrary exception",str(x))
        self.assertIsNotNone(u.load(self.con,p["task_id"]))
    def test_timeout_after_expiry_is_quarantined(self):
        l=self.claim(seconds=1);p=self.start(l)
        x=self.report(l,p,"transport_timeout",self.now+timedelta(seconds=1))
        self.assertEqual(x["disposition"],"RECONCILE")
        self.assertFalse(x["local_retry_candidate"])
    def test_conflicting_and_untyped_reports_denied(self):
        l=self.claim();p=self.start(l)
        with self.assertRaises(ValueError):self.report(l,p,True)
        self.report(l,p,"local_capacity_unavailable")
        with self.assertRaises(PermissionError):self.report(l,p,"local_store_busy")
        with self.assertRaises(PermissionError):self.ack(l,p)
    def test_cannot_forge_classification_ack(self):
        l=self.claim();p=self.start(l)
        with self.assertRaises(ValueError):self.ack(l,p,"local_failure_classified")
    def test_deleted_classification_fences_release(self):
        l=self.claim();p=self.start(l);self.report(l,p,"local_store_busy")
        self.con.execute("DELETE FROM cognitive_autonomy_retry_classifications")
        with self.assertRaises(ValueError):self.release(l)
    def test_failed_debit_rolls_back_classification_and_ack(self):
        l=self.claim();p=self.start(l)
        with patch('services.fabric.msc_autonomy_retry_budget.debit',side_effect=ValueError('failed debit')):
            with self.assertRaises(ValueError):self.report(l,p,'local_store_busy')
        self.assertIsNone(a.load(self.con,p['attempt_id'])['ack'])
        self.assertEqual(self.con.execute('SELECT COUNT(*) FROM cognitive_autonomy_retry_classifications').fetchone()[0],0)
        self.assertTrue(self.con.in_transaction)
    def test_classification_replay_clock_and_missing_debit_denied(self):
        l=self.claim();p=self.start(l);self.report(l,p,'local_store_busy',self.now+timedelta(seconds=1))
        with self.assertRaises(PermissionError):self.report(l,p,'local_store_busy')
        self.con.execute('DELETE FROM cognitive_autonomy_retry_debits')
        with self.assertRaises(ValueError):self.report(l,p,'local_store_busy',self.now+timedelta(seconds=1))
    def test_restart_preserves_classification(self):
        l=self.claim();p=self.start(l);x=self.report(l,p,"local_store_busy");self.con.commit()
        with sqlite3.connect(self.path) as peer:
            saved=a.load(peer,p["attempt_id"])
            self.assertEqual(r.load(peer,saved["start"],saved["ack"]),x)

    def test_retained_classification_blocks_resealed_ordinary_ack(self):
        l=self.claim();p=self.start(l)
        self.report(l,p,"local_store_busy")
        ack=a.load(self.con,p["attempt_id"])["ack"]
        material={k:v for k,v in ack.items() if k not in ("receipt_sha256","classification_sha256")}
        material["reason"]="review_recorded"
        self.con.execute("UPDATE cognitive_autonomy_attempt_acks SET receipt_json=? WHERE attempt_id=?",
            (json.dumps(a.seal(material),sort_keys=True),p["attempt_id"]))
        with self.assertRaises(ValueError):a.load(self.con,p["attempt_id"])
        with self.assertRaises(ValueError):t.require_no_pending_attempt(self.con,p["schedule_id"])

    def test_resealed_transient_after_lease_expiry_denied(self):
        claim=self.claim(seconds=1);start=self.start(claim)
        failure=self.report(claim,start,"local_store_busy")
        ack=a.load(self.con,start["attempt_id"])["ack"]
        failure["recorded_at"]=(self.now+timedelta(seconds=1)).isoformat()
        failure["receipt_sha256"]=digest({k:v for k,v in failure.items() if k!="receipt_sha256"})
        ack.update(recorded_at=failure["recorded_at"],classification_sha256=failure["receipt_sha256"])
        ack=a.seal({k:v for k,v in ack.items() if k!="receipt_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_retry_classifications SET receipt_json=?",(json.dumps(failure),))
        self.con.execute("UPDATE cognitive_autonomy_attempt_acks SET receipt_json=?",(json.dumps(ack),))
        with self.assertRaisesRegex(ValueError,"outside_reservation"):a.load(self.con,start["attempt_id"])
