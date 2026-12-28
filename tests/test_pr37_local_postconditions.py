import sqlite3
import unittest
from unittest.mock import patch
from datetime import datetime,timezone
from services.fabric.msc_local_postconditions import DDL,check,transport_status,no_op
from services.fabric.msc_decision_idempotency import DDL as OPS,bind,record
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
class PostconditionTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
        self.con.executescript(OPS);self.con.execute(DDL);self.con.execute("BEGIN IMMEDIATE")
        self.review={"cycle_id":"c","scope_sha256":"s","revision_sha256":"r","receipt_sha256":"review","operator_review_attested":True,"execution_approval":False}
        self.c={"cycle_id":"c"}
        self.b=bind("operation-key-0001","record_plan_review",self.review,{})
        for name,value in (("verify_cycle_plan_revision",{"scope_sha256":"s","revision_sha256":"r"}),("store_or_check",self.review)):
            p=patch("services.fabric.msc_local_postconditions."+name,return_value=value);p.start();self.addCleanup(p.stop)
    def check(self):return check(self.con,self.b,self.c,self.review,NOW)
    def test_missing_receipt_not_success(self):
        self.assertFalse(self.check()["local_postcondition_verified"])
    def test_verified_local_record_not_step_completion(self):
        record(self.con,self.b,self.review,NOW);r=self.check()
        self.assertTrue(r["local_postcondition_verified"])
        self.assertFalse(r["plan_step_completed"]);self.assertFalse(r["external_effect_verified"])
        self.assertEqual(self.check(),r)
    def test_wrong_result_denied(self):
        record(self.con,self.b,{},NOW)
        with self.assertRaises(ValueError):self.check()
    def test_tampered_postcondition_denied(self):
        record(self.con,self.b,self.review,NOW);self.check()
        self.con.execute("UPDATE cognitive_local_postconditions SET receipt_json='{}'")
        with self.assertRaises(ValueError):self.check()
    def test_http_success_not_verified(self):
        for status in (200,201,204,500):
            self.assertFalse(transport_status(status)["external_effect_verified"])
    def test_noop_match_not_verified(self):
        self.assertFalse(no_op("a","a")["native_no_op_verified"])
        self.assertEqual(no_op(None,None)["status"],"unverified_no_op")
    def test_other_review_grant_cannot_certify_operation(self):
        record(self.con,self.b,self.review,NOW)
        self.review={**self.review,'receipt_sha256':'other-grant'}
        with self.assertRaises(PermissionError):self.check()
    def test_review_scope_mismatch(self):
        self.review={**self.review,'scope_sha256':'other'}
        with self.assertRaises(PermissionError):self.check()
    def test_transaction_required(self):
        self.con.commit()
        with self.assertRaises(RuntimeError):self.check()
    def test_scope_mismatch(self):
        self.b["scope_sha256"]="other"
        with self.assertRaises(PermissionError):self.check()

    def test_failed_postcondition_readback_rolls_back_insert(self):
        record(self.con,self.b,self.review,NOW)
        self.con.execute("CREATE TRIGGER corrupt_post AFTER INSERT ON cognitive_local_postconditions BEGIN UPDATE cognitive_local_postconditions SET receipt_json='{}'; END")
        with self.assertRaises(ValueError):self.check()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_local_postconditions").fetchone()[0],0)

    def test_postcondition_timestamp_cannot_precede_operation_or_be_future(self):
        from datetime import timedelta
        record(self.con,self.b,self.review,NOW);self.check()
        for stamp in (NOW-timedelta(seconds=1),NOW+timedelta(seconds=1)):
            self.con.execute("UPDATE cognitive_local_postconditions SET created_at=?",(stamp.isoformat(),))
            with self.assertRaises(ValueError):self.check()

    def test_backing_review_must_match_exact_receipt(self):
        record(self.con,self.b,self.review,NOW)
        with patch("services.fabric.msc_local_postconditions.store_or_check",return_value={**self.review,"receipt_sha256":"different"}):
            with self.assertRaises(PermissionError):self.check()

    def test_strict_readback_does_not_adopt_missing_receipt(self):
        from services.fabric.msc_decision_idempotency import record
        record(self.con,self.b,self.review,NOW)
        with self.assertRaises(ValueError):
            check(self.con,self.b,self.c,self.review,NOW,allow_adoption=False)
        expected=self.check()
        self.assertEqual(check(self.con,self.b,self.c,self.review,NOW,allow_adoption=False),expected)
