import sqlite3
import unittest
from datetime import datetime,timezone
from services.fabric.msc_decision_idempotency import DDL,bind,lookup,record
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
KEY="review-operation-0001"
def review():
    return {"scope_sha256":"s","cycle_id":"c","revision_sha256":"r","receipt_sha256":"review",
            "operator_review_attested":True,"execution_approval":False}
def binding(r=None,params=None):
    return bind(KEY,"record_plan_review",r or review(),params or {})
class IdempotencyTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
        self.con.executescript(DDL)
        self.con.execute("BEGIN IMMEDIATE")
    def test_exact_replay(self):
        b=binding();self.assertIsNone(lookup(self.con,b))
        r=record(self.con,b,{"review":"recorded"},NOW)
        self.assertEqual(lookup(self.con,b),r)
    def test_changed_payload_conflicts(self):
        record(self.con,binding(),{},NOW)
        with self.assertRaises(PermissionError):lookup(self.con,binding(params={"changed":True}))
    def test_cross_scope_key_reuse_conflicts(self):
        record(self.con,binding(),{},NOW)
        with self.assertRaises(PermissionError):lookup(self.con,binding({**review(),"scope_sha256":"other"}))
    def test_rotated_grant_not_same_operation(self):
        record(self.con,binding(),{},NOW)
        with self.assertRaises(PermissionError):lookup(self.con,binding({**review(),"receipt_sha256":"new"}))
    def test_corrupt_receipt_denied(self):
        record(self.con,binding(),{},NOW)
        self.con.execute("UPDATE cognitive_decision_operations SET receipt_json='{}'")
        with self.assertRaises(ValueError):lookup(self.con,binding())
    def test_rollback_removes_receipt(self):
        record(self.con,binding(),{},NOW);self.con.rollback()
        self.assertIsNone(lookup(self.con,binding()))
    def test_invalid_key_and_grant(self):
        for k in ("short","a"*129,"invalid key 123456789"):
            with self.assertRaises(ValueError):bind(k,"record_plan_review",review(),{})
        with self.assertRaises(PermissionError):binding({**review(),"execution_approval":True})
