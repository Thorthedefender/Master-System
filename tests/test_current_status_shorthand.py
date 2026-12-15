"""CAP-009 status shorthand: isolated SQLite fake sources and read-only adapters."""
import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from services.system.msc_current_status_shorthand import (
    SCHEMA, execute_current_status_shorthand,
)

NOW = dt.datetime(2026,10,18,17,30,tzinfo=ZoneInfo("America/Chicago"))


class Store:
    def __init__(self,path):
        self.path=path
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE relational_runtime_heads(
                  relation_id TEXT,local_date TEXT,status TEXT,latest_run_id TEXT,
                  latest_event_sequence INTEGER,latest_snapshot_id TEXT,
                  latest_boot_receipt_id TEXT,latest_writeback_receipt_id TEXT
                );
                CREATE TABLE eod_closes(
                  relation_id TEXT,close_id TEXT,close_date TEXT,snapshot_id TEXT,
                  source_horizon TEXT,frozen INTEGER
                );
                CREATE TABLE relational_formal_eod_freezes(
                  close_id TEXT,relation_id TEXT,freeze_sha256 TEXT,status TEXT
                );
                CREATE TABLE snapshots(
                  snapshot_id TEXT,relation_id TEXT,as_of_time TEXT,
                  snapshot_kind TEXT,measurement_architecture TEXT,
                  model_epoch TEXT,created_at TEXT
                );
                CREATE TABLE evidence_events(
                  event_id TEXT,relation_id TEXT,ingest_sequence INTEGER,
                  event_time TEXT,available_to_engine_at TEXT,
                  runtime_eligible INTEGER
                );
            """)

    def connect(self):
        con=sqlite3.connect(self.path)
        con.row_factory=sqlite3.Row
        return con

    def get_relation(self,relation_id):
        if relation_id!="r1": raise KeyError(relation_id)
        return {"relation_id":relation_id}


class Runtime:
    def __init__(self):
        self.calls=[]
        self.valid=True
        self.branches=[]

    def verify_consistency(self,relation_id,*,run_id):
        self.calls.append(("verify",relation_id,run_id))
        return {"ok":self.valid}

    def list_pending_branches(self,relation_id,*,status,limit):
        self.calls.append(("branches",relation_id,status,limit))
        return self.branches


class Meter:
    def __init__(self):
        self.evaluation=None
        self.valid=True
        self.calls=[]

    def latest_evaluation(self,relation_id,*,local_date):
        self.calls.append(("latest",relation_id,local_date))
        return self.evaluation

    def verify_evaluation(self,evaluation_id):
        self.calls.append(("verify",evaluation_id))
        return {"ok":self.valid}


class StatusTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.store=Store(str(Path(t.name)/"status.sqlite"))
        self.runtime=Runtime()
        self.meter=Meter()

    def call(self,**kw):
        args={"command":"where are we at?","relation_id":"r1",
              "relational_store":self.store,"runtime":self.runtime,
              "meter":self.meter,"now":NOW}
        args.update(kw)
        return execute_current_status_shorthand(**args)

    def seed(self):
        with self.store.connect() as c:
            c.execute("""INSERT INTO relational_runtime_heads VALUES
                ('r1','2026-10-18','PASS_VERIFIED_READBACK','run1',3,'sn1','boot1','write1')""")
            c.execute("""INSERT INTO eod_closes VALUES
                ('r1','close1','2026-10-17','oldsn','cursor1',1)""")
            c.execute("""INSERT INTO relational_formal_eod_freezes VALUES
                ('close1','r1','sha1','FROZEN')""")
            c.execute("""INSERT INTO snapshots VALUES
                ('sn1','r1','2026-10-18T16:00:00-05:00',
                 'live','MSC-MUAC-0.3_R6','epoch1','2026-10-18T16:01:00Z')""")
            c.execute("""INSERT INTO evidence_events VALUES
                ('event1','r1',3,'2026-10-18T16:00:00-05:00',
                 '2026-10-18T16:01:00-05:00',1)""")
        self.meter.evaluation={
            "evaluation_id":"meter1","relation_id":"r1",
            "local_date":"2026-10-18","meter_state":"PARTIAL",
            "traffic_event_count":2,"action_observation_count":1,
        }
        self.runtime.branches=[
            {"relation_id":"r1","status":"OPEN","branch_id":"secret"}
        ]

    def test_absence_is_unknown_not_zero_or_rejection(self):
        out=self.call()
        self.assertEqual(out["schema"],SCHEMA)
        self.assertEqual(out["canonical_heads"]["formal_eod"]["status"],
                         "UNKNOWN_NO_FROZEN_FORMAL_BASELINE")
        self.assertIsNone(out["conversation_meter"]["traffic_event_count"])
        self.assertIn("today_conversation_meter_receipt",out["unknowns"])
        self.assertFalse(out["all_current_state_verified"])
        self.assertFalse(out["authority"]["missing_communication_is_rejection"])

    def test_native_receipts_remain_separate_from_source_parity(self):
        self.seed()
        out=self.call()
        self.assertEqual(out["canonical_heads"]["current_runtime"]["status"],
                         "CURRENT_DAY_NATIVE_RUNTIME_RECEIPTS_VERIFIED")
        self.assertEqual(out["canonical_heads"]["formal_eod"]["status"],
                         "FROZEN_NATIVE_FORMAL_BASELINE_REFERENCE")
        self.assertEqual(out["canonical_heads"]["current_live_wall"]["status"],
                         "TODAY_LIVE_SNAPSHOT_REFERENCE_WALL_UNVERIFIED")
        self.assertFalse(out["canonical_heads"]["current_live_wall"]["live_wall_values_verified"])
        self.assertFalse(out["source_project_parity_verified"])

    def test_verified_meter_is_only_today_scoped_derived(self):
        self.seed()
        out=self.call()
        self.assertEqual(out["conversation_meter"]["traffic_event_count"],2)
        self.assertTrue(out["conversation_meter"]["today_receipt_verified"])
        self.assertFalse(out["conversation_meter"]["current_source_horizon_verified"])
        self.assertFalse(out["conversation_meter"]["meter_is_relationship_or_consent_evidence"])

    def test_unverified_meter_redacts_values(self):
        self.seed()
        self.meter.valid=False
        out=self.call()
        self.assertEqual(out["conversation_meter"]["status"],"UNVERIFIED_METER_RECEIPT")
        self.assertIsNone(out["conversation_meter"]["traffic_event_count"])
        self.assertIsNone(out["conversation_meter"]["evaluation_id"])

    def test_cross_relation_meter_rejected_from_summary(self):
        self.seed()
        self.meter.evaluation["relation_id"]="another"
        out=self.call()
        self.assertFalse(out["conversation_meter"]["today_receipt_verified"])
        self.assertNotIn(("verify","meter1"),self.meter.calls)

    def test_prior_day_meter_not_presented_as_current(self):
        self.seed()
        self.meter.evaluation["local_date"]="2026-10-17"
        out=self.call()
        self.assertIsNone(out["conversation_meter"]["traffic_event_count"])

    def test_stale_runtime_head_marked_prior_day(self):
        self.seed()
        with self.store.connect() as c:
            c.execute("UPDATE relational_runtime_heads SET local_date='2026-10-17'")
        out=self.call()
        self.assertEqual(out["canonical_heads"]["current_runtime"]["status"],
                         "STALE_PRIOR_DAY_RUNTIME_HEAD")
        self.assertFalse(out["canonical_heads"]["current_runtime"]["native_receipts_verified"])

    def test_runtime_verifier_failure_is_explicit(self):
        self.seed()
        self.runtime.valid=False
        out=self.call()
        self.assertEqual(out["canonical_heads"]["current_runtime"]["status"],
                         "CURRENT_DAY_RUNTIME_RECEIPTS_UNVERIFIED")

    def test_formal_frozen_requires_matching_freeze_receipt(self):
        self.seed()
        with self.store.connect() as c:
            c.execute("UPDATE relational_formal_eod_freezes SET status='INVALID'")
        out=self.call()
        self.assertFalse(out["canonical_heads"]["formal_eod"]["native_freeze_reference_verified"])

    def test_live_snapshot_is_not_prior_formal(self):
        self.seed()
        out=self.call()
        self.assertNotEqual(out["canonical_heads"]["formal_eod"]["snapshot_id"],
                            out["canonical_heads"]["current_live_wall"]["snapshot_id"])
        self.assertFalse(out["canonical_heads"]["formal_eod"]["live_state_substituted_for_formal"])

    def test_open_branch_count_never_copies_private_data(self):
        self.seed()
        out=self.call()
        self.assertEqual(out["pending_branches"]["bounded_open_branch_count"],1)
        self.assertFalse(out["pending_branches"]["inventory_complete"])
        self.assertNotIn("secret",str(out))
        self.assertFalse(out["pending_branches"]["unobserved_reply_treated_as_negative"])

    def test_cross_relation_branch_fails_closed(self):
        self.seed()
        self.runtime.branches=[{"relation_id":"different","status":"OPEN"}]
        with self.assertRaises(RuntimeError):
            self.call()

    def test_closed_branch_fails_closed(self):
        self.seed()
        self.runtime.branches=[{"relation_id":"r1","status":"CLOSED"}]
        with self.assertRaises(RuntimeError):
            self.call()

    def test_unknown_phrase_never_queries_sources(self):
        for phrase in ("close the day","recalculate","",None,"Run Naughty Test"):
            with self.subTest(phrase=phrase),self.assertRaises(ValueError):
                self.call(command=phrase)
        self.assertEqual(self.runtime.calls,[])
        self.assertEqual(self.meter.calls,[])

    def test_scope_and_clock_fail_before_native_reads(self):
        for r in ("",None," r1 ","r 1","x"*129):
            with self.subTest(r=r),self.assertRaises(ValueError):
                self.call(relation_id=r)
        with self.assertRaises(ValueError):
            self.call(now=dt.datetime(2026,10,18))
        self.assertEqual(self.runtime.calls,[])

    def test_status_shorthand_phrases_are_supported(self):
        for command in ("status","show me where we're at",
                        "where are we at?","show current status"):
            with self.subTest(command=command):
                self.assertEqual(self.call(command=command)["source_capability"],"CAP-009")

    def test_route_requires_existing_relational_role_guard(self):
        source=Path("server_runtime.py").read_text(encoding="utf-8")
        i=source.index("    def _relational_post(")
        j=source.index("    def ",i+8)
        body=source[i:j]
        self.assertIn("if not self._relational_mutation_allowed():",body)
        self.assertIn('if route == "/api/relational/status/shorthand":',body)
        self.assertIn('set(body) != {"command", "relation_id"}',body)
        self.assertIn("execute_current_status_shorthand(",body)


if __name__ == "__main__":
    unittest.main()
