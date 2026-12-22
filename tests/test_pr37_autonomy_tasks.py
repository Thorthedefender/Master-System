import json
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_scheduler as s
from services.fabric import msc_autonomy_modes as m
from services.fabric.msc_goal_normalization import digest
from tests.test_pr37_autonomy_modes import NOW,grant,change,env
from tests.test_pr37_autonomy_scheduler import definition

class TaskTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"tasks.sqlite3";self.con=sqlite3.connect(self.path);self.addCleanup(self.con.close)
        self.con.execute("PRAGMA foreign_keys=ON")
        from services.fabric import msc_autonomy_review_leases as leases
        self.con.executescript(m.DDL+s.DDL+t.DDL+leases.DDL);self.con.execute("BEGIN IMMEDIATE")
        self.g=grant(mode="OBSERVE");change(self.con,self.g)
        self.e={**env(self.g),s.ENV:json.dumps([definition()])}
        s.reconcile(self.con,0,NOW,environ=self.e)
        self.now=NOW+timedelta(seconds=60)
        pin=s.schedule_row(self.con,"schedule-one")[0]
        self.nom=s.nominate(self.con,"schedule-one",1,pin["schedule_sha256"],self.now,environ=self.e)
        self.task=t.materialize(self.con,self.nom,self.now)
    def transition(self,target,reason,pin=None,now=None,environ=None):
        p=pin or self.task
        return t.transition(self.con,p["task_id"],p["revision"],p["task_sha256"],target,reason,
            now or self.now,environ=self.e if environ is None else environ)
    def test_nomination_materializes_once(self):
        self.assertEqual(t.materialize(self.con,self.nom,self.now),self.task)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_tasks").fetchone()[0],1)
    def test_reservation_is_not_worker_claim(self):
        r=self.transition("RESERVED","review_reservation")
        self.assertFalse(r["native_worker_claimed"]);self.assertFalse(r["execution_allowed"])
        with self.assertRaises(PermissionError):self.transition("RUNNING","worker_started",r)
    def test_illegal_and_terminal_reopen_denied(self):
        with self.assertRaises(PermissionError):self.transition("SUCCEEDED","worker_completed")
        r=self.transition("CANCELLED","operator_cancelled")
        with self.assertRaises(PermissionError):self.transition("QUEUED","review_revalidated",r)
    def test_stale_transition_pin_denied(self):
        self.transition("HELD","review_hold")
        with self.assertRaises(PermissionError):self.transition("RESERVED","review_reservation")
    def test_revocation_blocks_reservation_and_requeue(self):
        with self.assertRaises(PermissionError):self.transition("RESERVED","review_reservation",environ={s.ENV:self.e[s.ENV]})
        r=self.transition("HELD","mode_changed")
        with self.assertRaises(PermissionError):self.transition("QUEUED","review_revalidated",r,environ={})
    def test_expiry_revalidated(self):
        with self.assertRaises(PermissionError):self.transition("EXPIRED","schedule_window_expired")
        later=self.now+timedelta(seconds=60)
        with self.assertRaises(PermissionError):self.transition("RESERVED","review_reservation",now=later)
        r=self.transition("EXPIRED","schedule_window_expired",now=later)
        self.assertEqual(r["state"],"EXPIRED")
    def test_restart_preserves_terminal_receipt(self):
        r=self.transition("CANCELLED","operator_cancelled");self.con.commit()
        with sqlite3.connect(self.path) as other:
            self.assertEqual(t.load(other,r["task_id"]),r)
    def test_resealed_task_owner_or_deadline_denied(self):
        for change in ({'owner':'other'},{'expires_at':(self.now+timedelta(seconds=120)).isoformat()}):
            r={**self.task,**change};r['task_sha256']=digest({k:v for k,v in r.items() if k!='task_sha256'})
            self.con.execute('UPDATE cognitive_autonomy_tasks SET receipt_json=?',(json.dumps(r),))
            with self.assertRaises(ValueError):t.load(self.con,self.task['task_id'])
    def test_event_deletion_detected(self):
        self.transition("HELD","review_hold")
        self.con.execute("DELETE FROM cognitive_autonomy_task_events WHERE revision=1")
        with self.assertRaises(ValueError):t.load(self.con,self.task["task_id"])
    def test_forged_nomination_denied(self):
        with self.assertRaises(PermissionError):t.materialize(self.con,{**self.nom,"sequence":99},self.now)
    def test_rollback_removes_task_and_nomination(self):
        self.con.rollback()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_tasks").fetchone()[0],0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_schedules").fetchone()[0],0)
    def test_historical_materialization_replay_returns_original_task(self):
        now=self.now+timedelta(seconds=60)
        pin=s.schedule_row(self.con,"schedule-one")[0]
        second=s.nominate(self.con,"schedule-one",1,pin["schedule_sha256"],now,environ=self.e)
        new=t.materialize(self.con,second,now)
        self.assertNotEqual(new["task_id"],self.task["task_id"])
        self.assertEqual(t.materialize(self.con,self.nom,now),self.task)

    def test_failed_event_write_preserves_task_and_lock_state(self):
        self.con.execute("CREATE TRIGGER reject_event BEFORE INSERT ON cognitive_autonomy_task_events BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.transition("RESERVED","review_reservation")
        self.assertEqual(t.load(self.con,self.task["task_id"]),self.task)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_conflict_locks").fetchone()[0],0)
        self.assertTrue(self.con.in_transaction)

    def test_materialization_replay_cannot_regress_task_clock(self):
        self.transition("CANCELLED","operator_cancelled",now=self.now+timedelta(seconds=1))
        with self.assertRaisesRegex(PermissionError,"clock_regressed"):
            t.materialize(self.con,self.nom,self.now)

    def test_explicit_policy_revocation_blocks_new_materialization(self):
        self.con.execute("DELETE FROM cognitive_autonomy_task_events")
        self.con.execute("DELETE FROM cognitive_autonomy_tasks")
        with self.assertRaises(PermissionError):t.materialize(self.con,self.nom,self.now,environ={})
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_tasks").fetchone()[0],0)
