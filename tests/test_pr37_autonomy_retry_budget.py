import sqlite3
import json
from services.fabric.msc_goal_normalization import digest
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_retry_backoff as b
from services.fabric import msc_autonomy_retry_budget as budget
from services.fabric import msc_autonomy_tasks as t
from tests import test_pr37_autonomy_retry_backoff as fixtures

class RetryBudgetTests(unittest.TestCase):
    setUp=fixtures.BackoffTests.setUp
    claim=fixtures.BackoffTests.claim
    start=fixtures.BackoffTests.start
    ack=fixtures.BackoffTests.ack
    release=fixtures.BackoffTests.release
    report=fixtures.BackoffTests.report
    transition=fixtures.BackoffTests.transition
    status=fixtures.BackoffTests.status
    failure=fixtures.BackoffTests.failure
    advance=fixtures.BackoffTests.advance
    def test_idempotent_debit_and_scope_binding(self):
        l=self.claim();p=self.start(l);r=self.report(l,p,"local_store_busy")
        self.assertEqual(self.report(l,p,"local_store_busy"),r)
        row=self.con.execute("SELECT receipt_json FROM cognitive_autonomy_retry_debits").fetchone()
        import json
        debit=json.loads(row[0])
        self.assertEqual(debit["mode_sha256"],l["task"]["mode_sha256"])
        self.assertEqual(debit["task_expires_at"],l["task"]["expires_at"])
        self.assertEqual(self.status()["remaining_failure_budget"],3)
        self.assertEqual(budget.debit(self.con,r,self.now)["used"],1)
    def test_release_and_generation_do_not_refund(self):
        q=self.failure();self.advance()
        q=self.failure(q);self.advance()
        self.assertEqual(self.status()["remaining_failure_budget"],2)
        self.assertEqual(q["expires_at"],self.task["expires_at"])
        self.assertEqual(q["mode_sha256"],self.task["mode_sha256"])
    def test_deleted_debit_fails_closed(self):
        self.failure()
        self.con.execute("DELETE FROM cognitive_autonomy_retry_debits")
        with self.assertRaises(ValueError):self.status()
    def test_deleted_attempt_history_does_not_reset_debit(self):
        self.failure()
        self.con.execute("DELETE FROM cognitive_autonomy_retry_classifications")
        self.con.execute("DELETE FROM cognitive_autonomy_attempt_acks")
        with self.assertRaises(PermissionError):self.status()
    def test_resealed_boolean_debit_denied(self):
        self.failure();r=json.loads(self.con.execute('SELECT receipt_json FROM cognitive_autonomy_retry_debits').fetchone()[0])
        r['ordinal']=True;r['debit_sha256']=digest({k:v for k,v in r.items() if k!='debit_sha256'})
        self.con.execute('UPDATE cognitive_autonomy_retry_debits SET receipt_json=?',(json.dumps(r),))
        with self.assertRaises(ValueError):self.status()
    def test_corrupt_debit_fails_closed(self):
        self.failure()
        self.con.execute("UPDATE cognitive_autonomy_retry_debits SET receipt_json='{}'")
        with self.assertRaises(ValueError):self.status()
    def test_restart_preserves_chain(self):
        self.failure();p=self.status();self.con.commit()
        with sqlite3.connect(self.path) as peer:
            peer.execute("BEGIN")
            self.assertEqual(b.inspect(peer,self.task["schedule_id"],self.now),p)
    def test_rollback_does_not_leave_partial_charge(self):
        self.con.commit();self.con.execute("BEGIN IMMEDIATE")
        self.failure();self.con.rollback();self.con.execute("BEGIN IMMEDIATE")
        self.assertEqual(self.status()["remaining_failure_budget"],4)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_retry_debits").fetchone()[0],0)

    def test_resealed_extra_refund_claim_denied(self):
        self.failure()
        r=json.loads(self.con.execute("SELECT receipt_json FROM cognitive_autonomy_retry_debits").fetchone()[0])
        r["refundable"]=True
        r["debit_sha256"]=digest({k:v for k,v in r.items() if k!="debit_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_retry_debits SET receipt_json=?",(json.dumps(r),))
        with self.assertRaises(ValueError):self.status()

    def test_direct_validation_cannot_hide_retained_classification(self):
        self.failure()
        self.con.execute("DELETE FROM cognitive_autonomy_retry_debits")
        with self.assertRaisesRegex(ValueError,"history_mismatch"):
            budget.validate(self.con,self.task["schedule_id"],[],self.now)
