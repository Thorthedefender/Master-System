"""CAP-246 isolated runtime metadata and derived receipt fixtures."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_data_center_metaphor import (
    build_data_center_metaphor, record_data_center_metaphor,
)


class Store:
    def __init__(self, path):
        self.path = path
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE relations(relation_id TEXT PRIMARY KEY);
                INSERT INTO relations VALUES('r'),('other');
                CREATE TABLE relational_runtime_runs(
                  run_id TEXT PRIMARY KEY, relation_id TEXT, local_date TEXT, mode TEXT,
                  status TEXT, source_horizon_sequence INTEGER, started_at TEXT,
                  completed_at TEXT, metadata_json TEXT);
                INSERT INTO relational_runtime_runs VALUES(
                  'run','r','2026-09-17','historical','PASS',12,'start','end','private-run-payload');
                CREATE TABLE relational_stage_results(
                  run_id TEXT, phase TEXT, ordinal INTEGER, stage TEXT, status TEXT, detail_json TEXT);
                INSERT INTO relational_stage_results VALUES(
                  'run','analytic',1,'DECISION','FAIL','private-stage-payload');
                CREATE TABLE relational_feature_results(
                  run_id TEXT,feature_key TEXT,owner TEXT,status TEXT,output_json TEXT);
                INSERT INTO relational_feature_results VALUES(
                  'run','DC_OBS10','relationship_state','PASS','private-feature-payload');
                CREATE TABLE relational_runtime_receipts(
                  receipt_id TEXT,relation_id TEXT,run_id TEXT,receipt_kind TEXT,status TEXT,
                  created_at TEXT,payload_json TEXT);
                INSERT INTO relational_runtime_receipts VALUES(
                  'receipt','r','run','BOOT','PASS','now','private-receipt-payload');
            """)

    def connect(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        return con

    def get_relation(self, relation_id):
        if relation_id not in ("r", "other"):
            raise KeyError(relation_id)


class DataCenterTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(str(Path(temp.name) / "dcm.db"))
        self.kw = dict(relation_id="r", run_id="run", store=self.store)

    def build(self, **kw):
        return build_data_center_metaphor(**{**self.kw, **kw})

    def record(self, **kw):
        return record_data_center_metaphor(**{**self.kw, "request_id": "req",
                                              "confirm_record": True, **kw})

    def test_nine_semantics_and_distinct_abbreviations(self):
        item = self.build()
        self.assertEqual(len(item["slots"]), 9)
        self.assertEqual(item["model_abbreviation"], "DCM")
        self.assertEqual(item["durable_dyadic_choice_abbreviation"], "DC")

    def test_native_topology_metadata(self):
        item = self.build()
        self.assertEqual(item["native_topology"]["features"]["records"][0]["owner"], "relationship_state")
        self.assertEqual(item["native_topology"]["run"]["source_horizon_sequence"], 12)

    def test_no_payload_leak(self):
        self.assertNotIn("private-", str(self.build()))

    def test_native_pass_not_relational_authority(self):
        item = self.build()
        self.assertIsNone(item["selection"])
        self.assertIsNone(item["enactment"])
        self.assertIsNone(item["consent"])
        self.assertIsNone(item["slots"]["BackboneHealth"]["value"])
        self.assertFalse(item["authority"]["metaphor_is_evidence"])

    def test_missing_run_is_unknown(self):
        item = self.build(run_id=None)
        self.assertIsNone(item["native_topology"])
        self.assertTrue(all(s["value"] is None and s["status"] == "UNKNOWN_NO_SCOPED_SOURCE"
                            for s in item["slots"].values()))

    def test_wrong_relation(self):
        with self.assertRaises(ValueError):
            self.build(relation_id="other")

    def test_cross_relation_receipt(self):
        with self.store.connect() as con:
            con.execute("UPDATE relational_runtime_receipts SET relation_id='other'")
        with self.assertRaises(ValueError):
            self.build()

    def test_historical_not_current(self):
        item = self.build()["native_topology"]
        self.assertEqual(item["run"]["mode"], "historical")
        self.assertFalse(item["currentness_verified"])
        self.assertFalse(item["historical_run_promoted_to_current"])

    def test_failed_stage_preserved(self):
        item = self.build()["slots"]["FaultAlarms"]["source"]
        self.assertIn({"kind":"stage","key":"DECISION","status":"FAIL"},
                      item["recorded_technical_statuses"])
        self.assertFalse(item["absence_of_alarm_means_clearance"])

    def test_no_delivery_or_activation_inference(self):
        item = self.build()
        self.assertIsNone(item["packet_delivery"])
        self.assertIsNone(item["mutual_session"])
        self.assertFalse(item["availability_implies_activation"])
        self.assertFalse(item["packet_delivery_implies_authorization"])

    def test_bounded_rows(self):
        with self.store.connect() as con:
            con.executemany("INSERT INTO relational_stage_results VALUES(?,?,?,?,?,?)",
                            [("run","analytic",i+2,"STAGE"+str(i),"PASS","") for i in range(201)])
        inv = self.build()["native_topology"]["stages"]
        self.assertEqual(len(inv["records"]), 200)
        self.assertTrue(inv["truncated"])
        self.assertFalse(inv["complete_topology_verified"])

    def test_explicit_confirmation(self):
        with self.assertRaises(PermissionError):
            self.record(confirm_record=1)

    def test_retry_stable_and_conflict(self):
        first = self.record()
        with self.store.connect() as con:
            con.execute("UPDATE relational_runtime_runs SET status='FAIL'")
        retry = self.record()
        self.assertEqual(first["receipt_id"], retry["receipt_id"])
        self.assertEqual(retry["native_topology"]["run"]["status"], "PASS")
        self.assertTrue(retry["deduplicated"])
        with self.assertRaises(ValueError):
            self.record(run_id=None)

    def test_append_only(self):
        self.record()
        with self.store.connect() as con:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("UPDATE cap246_data_center_metaphors SET report_json='{}'")
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("DELETE FROM cap246_data_center_metaphors")

    def test_no_runtime_mutation(self):
        self.record()
        with self.store.connect() as con:
            self.assertEqual(con.execute("SELECT status FROM relational_runtime_runs").fetchone()[0], "PASS")
            self.assertEqual(con.execute("SELECT COUNT(*) FROM relational_feature_results").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
