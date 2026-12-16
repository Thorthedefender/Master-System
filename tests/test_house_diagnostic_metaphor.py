"""CAP-244 isolated diagnostic mapping and persistence tests."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from services.relational.msc_house_diagnostic_metaphor import (
    build_house_diagnostic, record_house_diagnostic,
)


class Store:
    def __init__(self,path):
        self.path=path
        self.state_data={"ok":True,"relations":[{"relation_id":"r"}],
                         "relationship_wall":{},"snapshots":[],"active_gates":[]}
        with self.connect() as c:
            c.executescript("""
            CREATE TABLE relations(relation_id TEXT PRIMARY KEY);
            INSERT INTO relations VALUES('r');
            CREATE TABLE implementation_reliability_evaluations(
             evaluation_id TEXT,relation_id TEXT,horizon_kind TEXT,result_state TEXT,
             status TEXT,source_manifest_sha256 TEXT);
            """)
    def connect(self):
        c=sqlite3.connect(self.path);c.row_factory=sqlite3.Row;return c
    def get_relation(self,relation_id):
        if relation_id!="r":raise KeyError(relation_id)
    def state(self,*,relation_id,limit):
        return self.state_data


class Verifier:
    def __init__(self,ok=True):self.ok=ok
    def verify_evaluation(self,evaluation_id):
        return {"ok":self.ok,"schema":"MSC-IMPLEMENTATION-RELIABILITY-1.0",
                "evaluation_id":evaluation_id,"authority_law":"AUTH-014"}


class HouseDiagnosticTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.store=Store(str(Path(t.name)/"house.db"))
        self.kw={"relation_id":"r","reliability_evaluation_id":None,
                 "store":self.store,"reliability":Verifier()}
    def build(self,**kw):
        return build_house_diagnostic(**{**self.kw,**kw})
    def record(self,**kw):
        return record_house_diagnostic(**{**self.kw,"request_id":"req",
                                          "confirm_record":True,**kw})
    def receipt(self,relation="r",horizon="HISTORICAL"):
        with self.store.connect() as c:
            c.execute("INSERT INTO implementation_reliability_evaluations VALUES(?,?,?,?,?,?)",
                      ("ev",relation,horizon,"LINKED_FOLLOW_THROUGH_RELIABILITY_EVIDENCE",
                       "STATE_RESOLVED","hash"))
    def test_inspection_not_selection(self):
        r=self.build()
        self.assertFalse(r["house_inspection_is_moving_back_in"])
        self.assertIsNone(r["partner_selection"])
        self.assertIsNone(r["consent"])
    def test_empty_gate_list_not_clearance(self):
        r=self.build()
        self.assertEqual(r["structural_inspection"][2]["source"]["bounded_active_gate_count"],0)
        self.assertFalse(r["structural_inspection"][2]["source"]["effective_gate_state_verified"])
    def test_gate_payload_not_exposed(self):
        self.store.state_data["active_gates"]=[{"relation_id":"r","private":"secret"}]
        self.assertNotIn("secret",str(self.build()))
    def test_cross_relation_rejected(self):
        self.store.state_data["active_gates"]=[{"relation_id":"other"}]
        with self.assertRaises(ValueError):self.build()
    def test_snapshot_scope_rejected(self):
        self.store.state_data["snapshots"]=[{"relation_id":"other"}]
        with self.assertRaises(ValueError):self.build()
    def test_no_reliability_receipt_unknown(self):
        self.assertIsNone(self.build()["operator_inspection"]["source"]["result_state"])
    def test_verified_historical_reliability_not_current(self):
        self.receipt()
        s=self.build(reliability_evaluation_id="ev")["operator_inspection"]["source"]
        self.assertTrue(s["receipt_integrity_verified"])
        self.assertEqual(s["horizon_kind"],"HISTORICAL")
        self.assertFalse(s["operator_readiness_verified"])
    def test_unverified_reliability_withholds_result(self):
        self.receipt()
        s=self.build(reliability_evaluation_id="ev",reliability=Verifier(False))["operator_inspection"]["source"]
        self.assertIsNone(s["result_state"])
    def test_cross_relation_receipt_rejected(self):
        self.receipt(relation="other")
        with self.assertRaises(ValueError):self.build(reliability_evaluation_id="ev")
    def test_literal_confirmation(self):
        with self.assertRaises(PermissionError):self.record(confirm_record=1)
    def test_retry_stable(self):
        a=self.record()
        self.store.state_data["active_gates"]=[{"relation_id":"r"}]
        b=self.record()
        self.assertEqual(a["receipt_id"],b["receipt_id"])
        self.assertTrue(b["deduplicated"])
        self.assertFalse(b["receipt_is_fresh_diagnostic"])
    def test_request_conflict(self):
        self.record()
        self.receipt()
        with self.assertRaises(ValueError):self.record(reliability_evaluation_id="ev")
    def test_append_only(self):
        self.record()
        with self.store.connect() as c:
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("DELETE FROM cap244_house_diagnostics")
    def test_missing_wiring_unknown(self):
        self.assertIsNone(self.build()["structural_inspection"][1]["source"]["value"])
    def test_metaphor_not_evidence(self):
        self.assertFalse(self.build()["authority"]["metaphor_is_evidence"])


if __name__=="__main__":
    unittest.main()
