"""Isolated CAP-245 receipt and semantic-boundary fixtures."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_fuel_tank_metaphor import (
    build_fuel_tank_metaphor, record_fuel_tank_metaphor,
)


class Store:
    def __init__(self, path):
        self.path = path
        self.snapshot = {
            "snapshot_id": "s", "relation_id": "r", "snapshot_kind": "live",
            "as_of_time": "2026-09-17T16:18:00-05:00", "coordinates": [
                {"node_key": "R", "coordinate_key": "willingness",
                 "floor_value": 4, "live_value": 8, "floor_confidence": 0.7,
                 "source_type": "calibrated", "observability": "observed"}]}
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE relations(relation_id TEXT PRIMARY KEY);
                INSERT INTO relations VALUES('r');
                CREATE TABLE relational_migration_wall_snapshots(
                  relation_id TEXT,snapshot_id TEXT,state_role TEXT,usable_as_current_seed INTEGER);
                CREATE TABLE vapor_field_evaluations(
                  evaluation_id TEXT,relation_id TEXT,domain_key TEXT,horizon_kind TEXT,
                  vapor_field_json TEXT,status TEXT,source_manifest_sha256 TEXT,
                  evaluation_fingerprint TEXT);
            """)

    def connect(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        return con

    def get_relation(self, relation_id):
        if relation_id != "r":
            raise KeyError(relation_id)

    def get_snapshot(self, snapshot_id):
        if snapshot_id != "s":
            raise KeyError(snapshot_id)
        return self.snapshot


class Vapor:
    def __init__(self, ok=True):
        self.ok = ok

    def verify_evaluation(self, evaluation_id):
        return {"ok": self.ok, "schema": "MSC-VAPOR-FIELD-1.0",
                "evaluation_id": evaluation_id, "source_manifest_sha256": "hash",
                "evaluation_fingerprint": "fingerprint"}


class FuelTankTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(str(Path(temp.name) / "tank.db"))
        self.kw = dict(relation_id="r", node_key="R", coordinate_key="willingness",
                       snapshot_id="s", vapor_evaluation_id=None, store=self.store,
                       vapor=Vapor())

    def build(self, **kw):
        return build_fuel_tank_metaphor(**{**self.kw, **kw})

    def record(self, **kw):
        return record_fuel_tank_metaphor(**{**self.kw, "request_id": "req",
                                            "confirm_record": True, **kw})

    def vapor_row(self, domain="R", relation="r", field=True):
        data = {"presence": "YES", "density": "HIGH", "persistence": "EPISODIC",
                "coherence": "DOMAIN_COHERENT", "reach_depth": "UPPER",
                "valence": "MIXED", "source_diversity": 2} if field else None
        with self.store.connect() as con:
            con.execute("INSERT INTO vapor_field_evaluations VALUES(?,?,?,?,?,?,?,?)",
                        ("v", relation, domain, "historical", json.dumps(data),
                         "STATE_RESOLVED" if field else "UNKNOWN_NO_DATA", "hash", "fingerprint"))

    def test_separate_floor_live_confidence(self):
        item = self.build()
        self.assertEqual(item["settled_sediment_liquid"]["value"], 4)
        self.assertEqual(item["live_liquid"]["value"], 8)
        self.assertEqual(item["floor_confidence"]["value"], 0.7)
        self.assertIsNone(item["settlement_density"]["value"])

    def test_missing_floor_not_inferred(self):
        self.store.snapshot["coordinates"][0]["floor_value"] = None
        self.assertIsNone(self.build()["settled_sediment_liquid"]["value"])

    def test_no_snapshot_unknown(self):
        self.assertIsNone(self.build(snapshot_id=None)["live_liquid"]["value"])

    def test_zero_is_not_missing(self):
        self.store.snapshot["coordinates"][0]["floor_value"] = 0
        self.assertEqual(self.build()["settled_sediment_liquid"]["value"], 0)

    def test_snapshot_scope(self):
        self.store.snapshot["relation_id"] = "other"
        with self.assertRaises(ValueError):
            self.build()

    def test_archived_live_not_current(self):
        with self.store.connect() as con:
            con.execute("INSERT INTO relational_migration_wall_snapshots VALUES('r','s','historical',0)")
        source = self.build()["live_liquid"]["source"]
        self.assertEqual(source["migration_role"], "historical")
        self.assertFalse(source["currentness_verified"])

    def test_high_mixed_vapor_not_selection(self):
        self.vapor_row()
        item = self.build(vapor_evaluation_id="v")
        self.assertEqual(item["vapor_fumes"]["value"]["density"], "HIGH")
        self.assertEqual(item["vapor_fumes"]["value"]["valence"], "MIXED")
        self.assertEqual(item["vapor_fumes"]["source"]["horizon_kind"], "historical")
        self.assertFalse(item["common_horizon_verified"])
        self.assertIsNone(item["selection"])
        self.assertIsNone(item["consent"])

    def test_no_vapor_measurement_is_unknown(self):
        self.vapor_row(field=False)
        item = self.build(vapor_evaluation_id="v")
        self.assertIsNone(item["vapor_fumes"]["value"])
        self.assertFalse(item["missing_measurement_means_no_traffic"])

    def test_cross_domain_vapor(self):
        self.vapor_row(domain="S")
        with self.assertRaises(ValueError):
            self.build(vapor_evaluation_id="v")

    def test_cross_relation_vapor(self):
        self.vapor_row(relation="other")
        with self.assertRaises(ValueError):
            self.build(vapor_evaluation_id="v")

    def test_bad_verification_rejected(self):
        self.vapor_row()
        with self.assertRaises(ValueError):
            self.build(vapor_evaluation_id="v", vapor=Vapor(False))

    def test_no_automatic_state_authority(self):
        item = self.build()
        self.assertFalse(item["authority"]["metaphor_is_evidence"])
        self.assertFalse(item["single_spike_promotes_floor"])
        self.assertIsNone(item["other_components"]["valves"]["value"])
        self.assertIsNone(item["enactment"])

    def test_literal_confirmation(self):
        with self.assertRaises(PermissionError):
            self.record(confirm_record=1)

    def test_retry_and_conflict(self):
        first = self.record()
        self.store.snapshot["coordinates"][0]["live_value"] = 9
        retry = self.record()
        self.assertTrue(retry["deduplicated"])
        self.assertEqual(first["receipt_id"], retry["receipt_id"])
        self.assertEqual(retry["live_liquid"]["value"], 8)
        with self.assertRaises(ValueError):
            self.record(snapshot_id=None)

    def test_append_only(self):
        self.record()
        with self.store.connect() as con:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("DELETE FROM cap245_tank_metaphors")


if __name__ == "__main__":
    unittest.main()
