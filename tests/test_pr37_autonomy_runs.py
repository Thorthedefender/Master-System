import json
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from services.fabric import msc_autonomy_runs as r, msc_autonomy_budget as b
from services.fabric.msc_goal_normalization import digest
from tests.test_pr37_autonomy_budget import NOW,LIMIT,COST,ENV

class RunTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"run.sqlite3";self.con=sqlite3.connect(self.path);self.addCleanup(self.con.close)
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);INSERT INTO cognitive_cycles VALUES('c');"+b.DDL+r.DDL)
        self.con.execute("BEGIN IMMEDIATE")
        self.c={"cycle_id":"c","goal":"review local contracts","runtime_context":{"project":"legacy-shared","policy_revision":"p"},
            "evidence":{"plan_graph":{"graph_sha256":digest("g")},"source_dependencies":{}}}
        self.pin={"declared":True,"scope_admitted":True,"revision_sha256":digest("r"),"scope_sha256":digest("s"),
            "objective_sha256":digest(self.c["goal"]),"graph_sha256":self.c["evidence"]["plan_graph"]["graph_sha256"]}
        self.a={"cycle_id":"c","project":"legacy-shared","revision_sha256":digest("r"),"scope_sha256":digest("s"),
            "mode_revision":1,"mode_sha256":digest("m"),"mode":"OBSERVE","review_receipt_sha256":digest("v"),
            "claim_allowed":False,"invocation_allowed":False,"execution_allowed":False}
        self.a["admission_sha256"]=digest(self.a)
        p=patch("services.fabric.msc_autonomy_runs.verify_cycle_plan_revision",return_value=self.pin)
        p.start();self.addCleanup(p.stop)
    def open(self):
        return r.open_run(self.con,"run",self.c,self.a,LIMIT,NOW+timedelta(seconds=5),NOW,environ=ENV)
    def charge(self,key,parent=None):
        return r.charge(self.con,"run",self.c,self.a,key,parent,COST,NOW,environ=ENV)
    def test_restart_preserves_objective_and_checkpoint(self):
        opened=self.open();charged=self.charge("a");self.con.commit()
        with sqlite3.connect(self.path) as other:
            recovered=r.recover(other,"run",NOW)
            self.assertEqual(recovered["run"],opened["run"])
            self.assertEqual(recovered["run"]["binding"]["objective_sha256"],digest(self.c["goal"]))
            self.assertEqual(recovered["checkpoint"],charged["checkpoint"])
            self.assertFalse(recovered["automatic_resume_allowed"])
    def test_terminal_survives_restart(self):
        self.open();terminal=r.close(self.con,"run","cancelled",NOW);self.con.commit()
        with sqlite3.connect(self.path) as other:
            self.assertEqual(r.recover(other,"run",NOW)["terminal"],terminal)
    def test_terminal_rejects_charge_and_changed_reason(self):
        self.open();r.close(self.con,"run","review_closed",NOW)
        with self.assertRaises(PermissionError):self.charge("a")
        with self.assertRaises(PermissionError):r.close(self.con,"run","cancelled",NOW)
    def test_changed_objective_denies(self):
        self.open();self.c["goal"]="other"
        with self.assertRaises(PermissionError):self.charge("a")
    def test_changed_mode_denies(self):
        self.open();self.a["mode_revision"]=2
        self.a["admission_sha256"]=digest({k:v for k,v in self.a.items() if k!="admission_sha256"})
        with self.assertRaises(PermissionError):self.charge("a")
    def test_duplicate_checkpoint_stable(self):
        self.open();a=self.charge("a");b=self.charge("a")
        self.assertEqual(a["checkpoint"],b["checkpoint"])
        self.assertFalse(b["debit"]["new_debit"])
    def test_deleted_debit_detected_by_checkpoint(self):
        self.open();self.charge("a")
        self.con.execute("DELETE FROM cognitive_autonomy_budget_debits")
        with self.assertRaises(ValueError):r.load(self.con,"run")
    def test_recovery_expired_is_held(self):
        self.open();s=r.recover(self.con,"run",NOW+timedelta(seconds=2))
        self.assertTrue(s["deadline_elapsed"]);self.assertFalse(s["automatic_resume_allowed"])
    def test_resealed_authority_or_off_mode_admission_denied(self):
        original=dict(self.a)
        for change in ({'grants_authority':True},{'native_dispatch_adapter_available':True},{'scope_expansion_allowed':True},{'mode':'OFF'},{'mode_revision':True}):
            self.a={**original,**change};self.a['admission_sha256']=digest({k:v for k,v in self.a.items() if k!='admission_sha256'})
            with self.assertRaises(PermissionError):self.open()
    def test_terminal_replay_clock_regression_denied(self):
        self.open();r.close(self.con,'run','review_closed',NOW+timedelta(seconds=1))
        with self.assertRaises(PermissionError):r.close(self.con,'run','review_closed',NOW)
        self.assertTrue(r.recover(self.con,'run',NOW)['clock_regressed'])
    def test_atomic_rollback_removes_run_and_budget(self):
        self.open();self.charge("a");self.con.rollback()
        with self.assertRaises(PermissionError):r.load(self.con,"run")
        with self.assertRaises(PermissionError):b.load(self.con,"run")

    def test_mode_off_closes_local_run_without_claiming_external_stop(self):
        self.open()
        result=r.close_mode_mismatches(self.con,{"effective_mode":"OFF"},NOW)
        self.assertEqual(result["local_review_runs_closed"],1)
        self.assertFalse(result["external_workers_stopped_verified"])
        self.assertEqual(r.load(self.con,"run")[2]["reason"],"mode_changed")
        with self.assertRaises(PermissionError):self.charge("a")

    def test_corrupt_run_remains_held_during_mode_cleanup(self):
        self.open()
        self.con.execute("UPDATE cognitive_autonomy_runs SET checkpoint_json='{}'")
        result=r.close_mode_mismatches(self.con,{"effective_mode":"OFF"},NOW)
        self.assertEqual(result["local_review_runs_held"],1)
        self.assertEqual(result["local_review_runs_closed"],0)
        self.assertIsNone(self.con.execute("SELECT terminal_json FROM cognitive_autonomy_runs").fetchone()[0])

    def test_failed_run_insert_leaves_no_orphan_budget(self):
        self.con.execute("CREATE TRIGGER reject_run BEFORE INSERT ON cognitive_autonomy_runs BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.open()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_budgets").fetchone()[0],0)
        self.assertTrue(self.con.in_transaction)

    def test_failed_checkpoint_write_leaves_no_debit(self):
        opened=self.open()
        self.con.execute("CREATE TRIGGER corrupt_checkpoint AFTER UPDATE OF checkpoint_json ON cognitive_autonomy_runs BEGIN UPDATE cognitive_autonomy_runs SET checkpoint_json='{}'; END")
        with self.assertRaises(ValueError):self.charge("a")
        self.assertEqual(r.load(self.con,"run")[1],opened["checkpoint"])
        self.assertEqual(b.load(self.con,"run")[2],{})

    def test_stopped_run_reconciliation_closes_without_refund_or_dispatch(self):
        from services.fabric import msc_autonomy_pause as pause
        for ddl in pause.DDL.split(";"):
            if ddl.strip():self.con.execute(ddl)
        self.open();self.charge("a")
        self.assertEqual(r.stop_inventory(self.con,NOW)["active_count"],1)
        with self.assertRaises(PermissionError):r.reconcile_stopped(self.con,NOW)
        pause.pause(self.con,0,0,NOW)
        result=r.reconcile_stopped(self.con,NOW)
        self.assertEqual(len(result["closed"]),1)
        self.assertFalse(result["external_workers_stopped_verified"])
        self.assertEqual(r.load(self.con,"run")[2]["reason"],"admission_stopped")
        self.assertEqual(b.load(self.con,"run")[1],COST)
        self.assertEqual(r.stop_inventory(self.con,NOW)["active_count"],0)
        self.assertEqual(r.reconcile_stopped(self.con,NOW)["closed"],[])

    def test_stop_inventory_rejects_orphan_budget(self):
        from tests.test_pr37_autonomy_budget import BIND
        b.open_budget(self.con,"run","c",BIND,LIMIT,NOW+timedelta(seconds=5),NOW,environ=ENV)
        with self.assertRaises(ValueError):r.stop_inventory(self.con,NOW)

    def test_expired_active_run_sweep_preserves_debit(self):
        self.open();self.charge("a")
        self.assertEqual(r.expire_active(self.con,NOW)["closed"],[])
        result=r.expire_active(self.con,NOW+timedelta(seconds=5))
        self.assertEqual(result["closed"][0]["reason"],"expired")
        self.assertEqual(b.load(self.con,"run")[1],COST)
        self.assertEqual(r.expire_active(self.con,NOW+timedelta(seconds=5))["closed"],[])

    def test_direct_run_charge_cannot_bypass_supersession(self):
        self.open();self.charge("a")
        self.con.execute("CREATE TABLE cognitive_plan_supersessions(previous_cycle_id TEXT)")
        self.con.execute("INSERT INTO cognitive_plan_supersessions VALUES('c')")
        with self.assertRaisesRegex(PermissionError,"revision_superseded"):self.charge("b")
        self.assertEqual(b.load(self.con,"run")[1],COST)

    def test_direct_budget_debit_cannot_desynchronize_run(self):
        opened=self.open()
        with self.assertRaises(PermissionError):
            b.charge(self.con,"run",opened["run"]["binding_sha256"],"a",None,COST,digest("action"),NOW,environ=ENV)
        self.assertEqual(r.load(self.con,"run")[1],opened["checkpoint"])
        self.charge("a")
        self.assertEqual(b.load(self.con,"run")[1],COST)

    def test_direct_pinned_debit_advances_linked_checkpoint_atomically(self):
        opened=self.open()
        debit=b.charge(self.con,"run",opened["run"]["binding_sha256"],"a",None,COST,digest("action"),NOW,
            environ=ENV,linked_checkpoint_sha256=opened["checkpoint"]["checkpoint_sha256"])
        self.assertTrue(debit["new_debit"])
        cp=r.load(self.con,"run")[1]
        self.assertEqual(cp["attempt_count"],1)
        self.assertEqual(cp["debit_head_sha256"],debit["receipt"]["debit_sha256"])
        self.assertEqual(cp["cumulative"],COST)
        with self.assertRaises(PermissionError):
            b.charge(self.con,"run",opened["run"]["binding_sha256"],"b",None,COST,digest("action"),NOW,
                environ=ENV,linked_checkpoint_sha256=opened["checkpoint"]["checkpoint_sha256"])
        self.assertEqual(r.load(self.con,"run")[1],cp)

    def test_direct_run_open_and_charge_obey_persisted_stop(self):
        from services.fabric import msc_autonomy_pause as pause
        self.con.commit();self.con.executescript(pause.DDL)
        self.con.execute("BEGIN IMMEDIATE")
        self.open()
        pause.pause(self.con,0,0,NOW)
        with self.assertRaisesRegex(PermissionError,"admission_paused"):self.charge("a")
        self.assertEqual(r.load(self.con,"run")[1]["attempt_count"],0)
        r.close(self.con,"run","admission_stopped",NOW)
        with self.assertRaisesRegex(PermissionError,"admission_paused"):self.open()
