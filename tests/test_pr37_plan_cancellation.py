import sqlite3
import json
from services.fabric.msc_goal_normalization import digest
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from services.fabric.msc_plan_cancellation import DDL,cancel,require_active,get

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
class CancellationTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.executescript("""CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);
            CREATE TABLE cognitive_deferred_decisions(cycle_id TEXT PRIMARY KEY,status TEXT,wake_json TEXT);
            INSERT INTO cognitive_deferred_decisions VALUES('c','waiting',NULL);
            INSERT INTO cognitive_deferred_decisions VALUES('other','waiting',NULL);""")
        from services.fabric.msc_resource_reservations import DDL as RESERVATIONS
        self.con.executescript(RESERVATIONS)
        self.con.execute(DDL)
        self.con.execute("INSERT INTO cognitive_deferred_decisions VALUES('parent','review_requested',?)",(self.wake("parent","c"),))
        self.con.commit()
        self.con.execute("BEGIN IMMEDIATE")
        self.c={"cycle_id":"c"}
        self.review={"cycle_id":"c","revision_sha256":"r","receipt_sha256":"review","operator_review_attested":True,"execution_approval":False}
        for name,value in (("verify_cycle_plan_revision",{"declared":True,"scope_admitted":True,"revision_sha256":"r","scope_sha256":"s"}),("load",[]),("recovery",{"uncertainties":[{"step_id":"a"}]})):
            p=patch("services.fabric.msc_plan_cancellation."+name,return_value=value);p.start();self.addCleanup(p.stop)
        p=patch("services.fabric.msc_plan_cancellation.reservations.release",return_value=None);self.release=p.start();self.addCleanup(p.stop)
    @staticmethod
    def wake(old,new):
        from services.fabric.msc_deferred_decisions import SCHEMA
        r={"schema":SCHEMA,"old_cycle_id":old,"new_cycle_id":new,"status":"review_requested",
            "execution_allowed":False,"grants_authority":False,"automatic_retry_allowed":False,"fresh_review_required":True}
        return json.dumps({**r,"wake_sha256":digest(r)})
    def cancel(self):return cancel(self.con,self.c,self.review,"operator_cancelled",NOW)
    def test_fence_and_targeted_cleanup(self):
        r=self.cancel()
        self.assertEqual(r["invalidated_deferred_cycle_ids"],["c","parent"])
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id='other'").fetchone()[0],"waiting")
        with self.assertRaises(PermissionError):require_active(self.con,"c")
    def test_uncertain_effect_not_reversed(self):
        r=self.cancel();self.assertEqual(r["reported_uncertain_steps"],["a"])
        self.assertFalse(r["external_effects_reversed"]);self.assertFalse(r["external_effect_inventory_complete"])
    def test_duplicate_no_repeat_release(self):
        self.assertEqual(self.cancel(),self.cancel());self.assertEqual(self.release.call_count,1)
    def test_changed_reason_denied(self):
        self.cancel()
        with self.assertRaises(PermissionError):cancel(self.con,self.c,self.review,"unsafe_to_continue",NOW)
    def test_wrong_revision_denied(self):
        self.review["revision_sha256"]="other"
        with self.assertRaises(PermissionError):self.cancel()
    def test_rollback_clears_fence_and_queue_changes(self):
        self.cancel();self.con.rollback()
        self.assertIsNone(get(self.con,"c"))
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id='c'").fetchone()[0],"waiting")
    def test_cleanup_failure_rolls_back_even_if_caught(self):
        self.release.side_effect=ValueError('release failed')
        with self.assertRaises(ValueError):self.cancel()
        self.assertIsNone(get(self.con,'c'))
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id='c'").fetchone()[0],'waiting')
    def test_resealed_external_claim_rejected(self):
        r=self.cancel();r['external_worker_stopped_verified']=True;r['cancellation_sha256']=digest({k:v for k,v in r.items() if k!='cancellation_sha256'})
        self.con.execute('UPDATE cognitive_plan_cancellations SET receipt_json=?',(json.dumps(r),))
        with self.assertRaises(ValueError):get(self.con,'c')
    def test_corruption_fails_closed(self):
        self.cancel();self.con.execute("UPDATE cognitive_plan_cancellations SET receipt_json='{}'")
        with self.assertRaises(ValueError):require_active(self.con,"c")

    def test_cancel_closes_linked_local_review_run(self):
        from services.fabric import msc_autonomy_runs as runs
        self.con.execute("CREATE TABLE cognitive_autonomy_runs(run_id TEXT,cycle_id TEXT)")
        self.con.execute("INSERT INTO cognitive_autonomy_runs VALUES('run','c')")
        run={"binding":{"revision_sha256":"r"}}
        terminal={"terminal_sha256":"terminal"}
        with patch.object(runs,"load",side_effect=[(run,{},None,{}),(run,{},terminal,{})]),patch.object(runs,"close",return_value=terminal) as close:
            r=self.cancel()
        close.assert_called_once_with(self.con,"run","cancelled",NOW)
        self.assertEqual(r["local_review_run_terminal_sha256"],"terminal")
        self.assertFalse(r["external_worker_stopped_verified"])

    def test_cancel_replay_rejects_restored_deferred_work(self):
        self.cancel()
        self.con.execute("UPDATE cognitive_deferred_decisions SET status='waiting' WHERE cycle_id='c'")
        with self.assertRaises(ValueError):self.cancel()

    def test_transitive_cancel_across_superseded_bridge(self):
        self.con.execute("UPDATE cognitive_deferred_decisions SET status='superseded' WHERE cycle_id='parent'")
        self.con.execute("INSERT INTO cognitive_deferred_decisions VALUES('grandparent','review_requested',?)",(self.wake("grandparent","parent"),))
        r=self.cancel()
        self.assertEqual(r["invalidated_deferred_cycle_ids"],["c","grandparent"])
        self.assertEqual(self.cancel(),r)

    def test_regressed_cancel_replay_denied(self):
        from datetime import timedelta
        self.cancel()
        with self.assertRaises(PermissionError):cancel(self.con,self.c,self.review,"operator_cancelled",NOW-timedelta(seconds=1))

    def test_historical_uncertainty_cannot_disappear_on_cancel_replay(self):
        self.cancel()
        with patch("services.fabric.msc_plan_cancellation.recovery",return_value={"uncertainties":[]}):
            with self.assertRaises(ValueError):self.cancel()
