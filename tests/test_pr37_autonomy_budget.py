import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from services.fabric import msc_autonomy_budget as b
from services.fabric.msc_goal_normalization import digest
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
LIMIT={"steps":3,"elapsed_ms":1000,"cpu_ms":50,"disk_bytes":100,"effect_count":0}
COST={"steps":1,"elapsed_ms":100,"cpu_ms":10,"disk_bytes":10,"effect_count":0}
ENV={b.ENV:json.dumps(LIMIT)}
BIND=digest("binding");ACTION=digest("action")
class BudgetTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"budget.sqlite3";self.con=sqlite3.connect(self.path);self.addCleanup(self.con.close)
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);INSERT INTO cognitive_cycles VALUES('c');"+b.DDL)
        self.con.execute("BEGIN IMMEDIATE")
    def open(self,env=ENV,limits=LIMIT):
        return b.open_budget(self.con,"run","c",BIND,limits,NOW+timedelta(seconds=5),NOW,environ=env)
    def charge(self,key,parent=None,cost=COST,now=NOW,env=ENV):
        return b.charge(self.con,"run",BIND,key,parent,cost,ACTION,now,environ=env)
    def test_nested_retries_share_limit(self):
        self.open();self.charge("a");self.charge("b","a");self.charge("c","b")
        with self.assertRaises(PermissionError):self.charge("d","c")
    def test_restart_keeps_charges(self):
        self.open();self.charge("a");self.con.commit()
        with sqlite3.connect(self.path) as other:
            self.assertEqual(b.load(other,"run")[1],COST)
    def test_duplicate_does_not_start_work(self):
        self.open();r=self.charge("a");s=self.charge("a")
        self.assertEqual(r["receipt"],s["receipt"]);self.assertFalse(s["new_debit"]);self.assertFalse(s["work_may_start"])
    def test_changed_attempt_denied(self):
        self.open();self.charge("a")
        with self.assertRaises(PermissionError):self.charge("a",cost={**COST,"cpu_ms":20})
    def test_missing_policy_no_open(self):
        with self.assertRaises(PermissionError):self.open({})
    def test_policy_change_denies(self):
        self.open()
        with self.assertRaises(PermissionError):self.charge("a",env={b.ENV:json.dumps({**LIMIT,"steps":2})})
    def test_effect_and_zero_step_cost_denied(self):
        self.open()
        for cost in ({**COST,"effect_count":1},{**COST,"steps":0}):
            with self.assertRaises(ValueError):self.charge("a",cost=cost)
    def test_deadline_and_clock_rollback(self):
        self.open();self.charge("a",now=NOW+timedelta(milliseconds=100))
        for now in (NOW,NOW+timedelta(milliseconds=1000),NOW+timedelta(milliseconds=950)):
            with self.assertRaises(PermissionError):self.charge("b",now=now)
    def test_no_reset_per_cycle(self):
        self.open()
        with self.assertRaises(PermissionError):b.open_budget(self.con,"other","c",BIND,LIMIT,NOW+timedelta(seconds=5),NOW,environ=ENV)
    def test_ledger_corruption_denied(self):
        self.open();self.charge("a");self.con.execute("UPDATE cognitive_autonomy_budget_debits SET receipt_json='{}'")
        with self.assertRaises(ValueError):b.load(self.con,"run")
    def test_resealed_refundable_or_over_deadline_debit_denied(self):
        self.open();original=self.charge('a')['receipt']
        for change in ({'refundable':True},{'charged_at':(NOW+timedelta(milliseconds=950)).isoformat()},{'sequence':True}):
            r={**original,**change};r['debit_sha256']=digest({k:v for k,v in r.items() if k!='debit_sha256'})
            self.con.execute('UPDATE cognitive_autonomy_budget_debits SET receipt_json=?',(json.dumps(r),))
            with self.assertRaises(ValueError):b.load(self.con,'run')
    def test_resealed_physical_enforcement_claim_denied(self):
        r=self.open();r['physical_limits_verified']=True;r['budget_sha256']=digest({k:v for k,v in r.items() if k!='budget_sha256'})
        self.con.execute('UPDATE cognitive_autonomy_budgets SET receipt_json=?',(json.dumps(r),))
        with self.assertRaises(ValueError):b.load(self.con,'run')
    def test_rollback_no_budget(self):
        self.open();self.charge("a");self.con.rollback()
        with self.assertRaises(PermissionError):b.load(self.con,"run")

    def test_corrupt_debit_write_rolls_back_only_debit(self):
        self.open()
        self.con.execute("CREATE TRIGGER corrupt_debit AFTER INSERT ON cognitive_autonomy_budget_debits BEGIN UPDATE cognitive_autonomy_budget_debits SET receipt_json='{}'; END")
        with self.assertRaises(ValueError):self.charge("a")
        self.assertEqual(b.load(self.con,"run")[2],{})
        self.assertTrue(self.con.in_transaction)
        self.con.execute("DROP TRIGGER corrupt_debit")
        self.assertTrue(self.charge("a")["new_debit"])

    def test_linked_run_requires_current_checkpoint_and_nonterminal_state(self):
        from services.fabric import msc_autonomy_runs as runs
        from unittest.mock import patch
        self.open()
        self.con.execute("CREATE TABLE cognitive_autonomy_runs(run_id TEXT,cycle_id TEXT)")
        self.con.execute("INSERT INTO cognitive_autonomy_runs VALUES('run','c')")
        cp={"checkpoint_sha256":"checkpoint"}
        with patch.object(runs,"load",return_value=({},cp,None,{})):
            with self.assertRaises(PermissionError):self.charge("a")
            with self.assertRaises(PermissionError):
                b.charge(self.con,"run",BIND,"a",None,COST,ACTION,NOW,environ=ENV,linked_checkpoint_sha256="wrong")
        with patch.object(runs,"load",return_value=({},cp,{"reason":"cancelled"},{})):
            with self.assertRaises(PermissionError):
                b.charge(self.con,"run",BIND,"b",None,COST,ACTION,NOW,environ=ENV,linked_checkpoint_sha256="checkpoint")
        self.assertEqual(b.load(self.con,"run")[1],{k:0 for k in COST})

    def test_remaining_envelope_tracks_debits_and_wall(self):
        self.open();self.charge("one")
        remaining=b.remaining(self.con,"run",NOW+timedelta(milliseconds=800))
        self.assertEqual(remaining["logical_remaining"]["steps"],2)
        self.assertEqual(remaining["logical_remaining"]["elapsed_ms"],200)
        self.assertFalse(remaining["physical_usage_verified"])
        self.assertEqual(b.remaining(self.con,"run",NOW+timedelta(seconds=1))["logical_remaining"]["steps"],0)
