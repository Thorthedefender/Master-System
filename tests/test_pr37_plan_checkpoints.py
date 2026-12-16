import sqlite3
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from services.fabric.msc_plan_checkpoints import DDL,initialize,recovery,report_uncertain,reconciliation_model

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def fixture():
    return {"cycle_id":"a","evidence":{"plan_revision":{"declared":True,"scope_admitted":True,"revision_sha256":"rev"},
        "plan_graph":{"steps":[{"id":"a","depends_on":[]},{"id":"b","depends_on":["a"]},{"id":"c","depends_on":[]}],"order":["a","b","c"],"required_closure":["a","b"]}}}
class CheckpointsTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
        self.con.execute("INSERT INTO cognitive_cycles VALUES('a')")
        self.con.executescript(DDL)
        p=patch("services.fabric.msc_plan_checkpoints.verify_cycle_plan_revision",side_effect=lambda c:c["evidence"]["plan_revision"])
        p.start();self.addCleanup(p.stop)
        self.c=fixture()
    def test_idempotent_initialization(self):
        a=initialize(self.con,self.c,NOW)
        self.assertEqual(a,initialize(self.con,self.c,NOW))
        self.assertEqual(a["verified_completed_steps"],[])
    def test_uncertain_step_and_dependents_held(self):
        initialize(self.con,self.c,NOW)
        report_uncertain(self.con,self.c,"a",NOW)
        r=recovery(self.con,self.c)
        self.assertEqual(r["reconciliation_held_steps"],["a","b"])
        self.assertFalse(r["automatic_retry_allowed"])
        self.assertIsNone(r["resume_step"])
    def test_duplicate_report_idempotent(self):
        initialize(self.con,self.c,NOW)
        self.assertEqual(report_uncertain(self.con,self.c,"b",NOW),report_uncertain(self.con,self.c,"b",NOW))
    def test_uninitialized_or_unknown_step_denied(self):
        with self.assertRaises(ValueError):report_uncertain(self.con,self.c,"a",NOW)
        initialize(self.con,self.c,NOW)
        with self.assertRaises(ValueError):report_uncertain(self.con,self.c,"x",NOW)
    def test_tampered_checkpoint_rejected(self):
        initialize(self.con,self.c,NOW)
        self.con.execute("UPDATE cognitive_plan_checkpoints SET receipt_json='{}' WHERE step_id='a'")
        with self.assertRaises(ValueError):recovery(self.con,self.c)
    def test_changed_revision_rejected(self):
        initialize(self.con,self.c,NOW)
        self.c["evidence"]["plan_revision"]["revision_sha256"]="new"
        with self.assertRaises(ValueError):recovery(self.con,self.c)
    def test_crash_window_not_retried(self):
        self.assertEqual(reconciliation_model(True,"unknown")["model_state"],"uncertain")
        for result in ("applied","not_applied","unknown"):
            self.assertFalse(reconciliation_model(True,result)["retry_allowed"])
