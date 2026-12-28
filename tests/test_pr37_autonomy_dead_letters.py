import sqlite3
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_dead_letters as d
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_scheduler as s
from services.fabric import msc_autonomy_dispatch_uncertainty as u
from tests import test_pr37_autonomy_retry_backoff as fixtures

class DeadLetterTests(unittest.TestCase):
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
    def page(self,**kw):
        return d.page(self.con,self.now,**kw)
    def test_healthy_and_live_attempt_excluded(self):
        self.assertEqual(self.page()["entries"],[])
        l=self.claim();self.start(l)
        self.assertEqual(self.page()["entries"],[])
    def test_cancelled_persisted_and_never_reopened(self):
        p=self.transition("CANCELLED","operator_cancelled")
        e=self.page()["entries"][0]
        self.assertTrue(e["terminal"]);self.assertIn("cancelled",e["reasons"])
        self.assertFalse(e["reopen_allowed"]);self.assertFalse(e["execution_allowed"])
        with self.assertRaises(PermissionError):self.transition("QUEUED","review_revalidated",p)
        self.con.commit()
        with sqlite3.connect(self.path) as peer:
            peer.execute("BEGIN")
            self.assertEqual(d.page(peer,self.now)["entries"],[e])
    def test_expired_attempt_requires_reconciliation_not_retry(self):
        l=self.claim(seconds=1);self.start(l)
        self.now+=timedelta(seconds=1)
        e=self.page()["entries"][0]
        self.assertIn("attempt_unresolved",e["reasons"])
        self.assertIn("lease_window_elapsed",e["reasons"])
        self.assertFalse(e["retry_allowed"])
        self.assertNotIn(l["token"],str(e))
    def test_permanent_failure_has_typed_reason(self):
        l=self.claim();p=self.start(l);self.report(l,p,"permission_denied")
        e=self.page()["entries"][0]
        self.assertIn("permanent_failure",e["reasons"])
        self.assertIn("permission_denied",e["failure_codes"])
        self.assertIn("resolve_failure_and_review_authority",e["recovery_prerequisites"])
    def test_uncertainty_never_asserts_effect(self):
        l=self.claim();p=self.start(l);self.report(l,p,"transport_timeout")
        e=self.page()["entries"][0]
        self.assertIn("dispatch_uncertain",e["reasons"])
        self.assertEqual(e["effect_status"],"NOT_INDEPENDENTLY_VERIFIED")
        self.assertIn("independently_reconcile_external_effect",e["recovery_prerequisites"])
    def test_budget_exhausted_queued_task_visible(self):
        q=None
        for n in range(4):
            q=self.failure(q)
            if n<3:self.advance()
        e=self.page()["entries"][0]
        self.assertEqual(e["state"],"QUEUED");self.assertFalse(e["terminal"])
        self.assertIn("retry_budget_exhausted",e["reasons"])
    def test_keyset_page_and_no_mutations(self):
        p=self.transition("CANCELLED","operator_cancelled")
        self.now+=timedelta(seconds=60)
        pin=s.schedule_row(self.con,p["schedule_id"])[0]
        nom=s.nominate(self.con,p["schedule_id"],1,pin["schedule_sha256"],self.now,environ=self.e)
        q=t.materialize(self.con,nom,self.now)
        before=self.con.total_changes
        first=self.page(limit=1)
        self.assertIsNotNone(first["next_after"])
        second=self.page(limit=1,after=first["next_after"])
        self.assertIsNone(second["next_after"])
        self.assertEqual([e["task_id"] for e in first["entries"]+second["entries"]],[p["task_id"]])
        self.assertEqual(self.con.total_changes,before)
        self.assertEqual(t.load(self.con,q["task_id"]),q)
    def test_corruption_is_not_silently_skipped(self):
        self.transition("CANCELLED","operator_cancelled")
        self.con.execute("DELETE FROM cognitive_autonomy_task_events")
        with self.assertRaises(ValueError):self.page()
    def test_deleted_hold_still_has_event_evidence(self):
        l=self.claim();u.report(self.con,l['task']['task_id'],l['lease']['generation'],'review-one',l['token'],'transport_timeout',self.now)
        self.con.execute('DELETE FROM cognitive_autonomy_dispatch_holds')
        e=self.page()['entries'][0]
        self.assertIn('dispatch_uncertain',e['reasons'])
        self.assertIn(t.load(self.con,l['task']['task_id'])['last_event_sha256'],e['evidence_sha256'])
        self.assertFalse(e['retry_allowed'])
    def test_direct_inspection_requires_transaction(self):
        self.con.commit()
        with self.assertRaises(RuntimeError):d.inspect_task(self.con,self.task['task_id'],self.now)
    def test_invalid_page_inputs(self):
        for kw in ({"limit":True},{"limit":33},{"after":"bad"}):
            with self.assertRaises(ValueError):self.page(**kw)

    def test_cancelled_pending_attempt_reports_retained_lock(self):
        l=self.claim();self.start(l)
        self.transition("CANCELLED","operator_cancelled",l["task"])
        entry=self.page()["entries"][0]
        self.assertIn("retained_conflict_lock",entry["reasons"])
        self.assertIn("reconcile_retained_target_lock",entry["recovery_prerequisites"])

    def test_orphan_lease_blocks_inventory(self):
        self.con.commit()
        self.con.execute("PRAGMA foreign_keys=OFF")
        self.con.execute("BEGIN IMMEDIATE")
        self.con.execute("INSERT INTO cognitive_autonomy_review_leases VALUES(?,?,?)",("0"*64,1,"{}"))
        with self.assertRaisesRegex(ValueError,"orphan_evidence"):self.page()
