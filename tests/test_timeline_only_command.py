"""CAP-014 bounded native chronology fixture coverage (not executed in GitHub)."""
import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.system.msc_timeline_only_command import execute_timeline_only_command


class Store:
    def __init__(self, path):
        self.path=path
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE relations (relation_id TEXT PRIMARY KEY);
                INSERT INTO relations VALUES ('rel-1');
                CREATE TABLE evidence_events (
                    event_id TEXT PRIMARY KEY, relation_id TEXT,
                    ingest_sequence INTEGER, event_time TEXT,
                    available_to_engine_at TEXT, ingested_at TEXT,
                    source_ref TEXT, source_revision_id TEXT,
                    evidence_unit_id TEXT, event_origin TEXT, source_tier TEXT,
                    runtime_eligible INTEGER, modality TEXT, channel TEXT
                );
            """)
    def connect(self):
        con=sqlite3.connect(self.path)
        con.row_factory=sqlite3.Row
        return con
    def get_relation(self, relation_id):
        if relation_id != "rel-1":
            raise KeyError(relation_id)
        return {"relation_id":relation_id}


class TimelineOnlyTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Store(str(Path(tmp.name)/"timeline.db"))
        self.base={"command":"timeline-only","relation_id":"rel-1","mode":"inspect","store":self.store}
    def run_command(self, **kw):
        return execute_timeline_only_command(**{**self.base,**kw})
    def event(self, eid="ev-1", relation="rel-1", event_time="2026-10-17T09:00:00-05:00",
              available="2026-10-17T09:05:00-05:00", ingested="2026-10-17T09:06:00-05:00",
              sequence=1):
        with self.store.connect() as con:
            con.execute("INSERT INTO evidence_events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(
                eid,relation,sequence,event_time,available,ingested,"source/private",
                "rev-1","unit-1","native","tier1",1,"text","chat"))
    def annotate(self, **kw):
        args={"mode":"annotate","request_id":"req-1","event_id":"ev-1",
              "annotation":"Human review needed","confirm_annotation":True}
        return self.run_command(**{**args,**kw})
    def test_inspect_empty_does_not_create_table(self):
        response=self.run_command()
        self.assertEqual(response["event_count"],0)
        with self.store.connect() as con:
            self.assertIsNone(con.execute("SELECT 1 FROM sqlite_master WHERE name='cap014_timeline_annotations'").fetchone())
    def test_inspect_order_uses_timezone_instants(self):
        self.event("ev-2",event_time="2026-10-17T10:00:00-05:00",sequence=1)
        self.event("ev-1",event_time="2026-10-17T09:00:00-05:00",sequence=2)
        self.assertEqual([x["event_id"] for x in self.run_command()["events"]],["ev-1","ev-2"])
    def test_inspect_bounded_and_truncation_signaled(self):
        self.event("ev-1")
        self.event("ev-2",sequence=2)
        item=self.run_command(limit=1)
        self.assertEqual(item["event_count"],1)
        self.assertTrue(item["truncated"])
        self.assertFalse(item["full_source_horizon_verified"])
    def test_invalid_limit_and_bool_rejected(self):
        for n in (True,0,101,"20"):
            with self.subTest(n=n),self.assertRaises(ValueError):
                self.run_command(limit=n)
    def test_cutoff_excludes_future_available(self):
        self.event(available="2026-10-20T09:00:00-05:00")
        item=self.run_command(knowledge_cutoff="2026-10-18T00:00:00-05:00")
        self.assertEqual(item["event_count"],0)
    def test_cutoff_excludes_late_ingested(self):
        self.event(ingested="2026-10-20T09:00:00-05:00")
        item=self.run_command(knowledge_cutoff="2026-10-18T00:00:00-05:00")
        self.assertEqual(item["event_count"],0)
    def test_cutoff_naive_rejected(self):
        with self.assertRaises(ValueError):
            self.run_command(knowledge_cutoff="2026-10-18T00:00:00")
    def test_annotation_is_not_an_event(self):
        self.event()
        before=self.run_command()
        receipt=self.annotate()
        after=self.run_command()
        self.assertEqual(before["event_count"],after["event_count"])
        self.assertEqual(after["events"][0]["owner_annotation_count_not_evidence"],1)
        self.assertFalse(receipt["evidence_event_mutated"])
        self.assertFalse(receipt["live_or_formal_wall_mutated"])
    def test_literal_confirmation_required(self):
        self.event()
        for value in (1,"true",None,False):
            with self.subTest(value=value),self.assertRaises(PermissionError):
                self.annotate(confirm_annotation=value)
    def test_replay_idempotent_and_conflict_safe(self):
        self.event()
        first=self.annotate()
        second=self.annotate()
        self.assertEqual(first["annotation_id"],second["annotation_id"])
        self.assertTrue(second["deduplicated"])
        with self.assertRaises(ValueError):
            self.annotate(annotation="different")
    def test_cross_relation_event_rejected(self):
        self.event(relation="other")
        with self.assertRaises(ValueError):
            self.annotate()
    def test_invalid_event_clock_blocks_annotation(self):
        self.event(event_time="yesterday")
        with self.assertRaises(ValueError):
            self.annotate()
    def test_append_only_trigger_rejects_update(self):
        self.event()
        self.annotate()
        with self.store.connect() as con:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("UPDATE cap014_timeline_annotations SET status='PASS'")
    def test_rejects_inspect_annotation_mix(self):
        with self.assertRaises(ValueError):
            self.run_command(event_id="ev-1")
    def test_rejects_wrong_mode_or_broad_command(self):
        for changes in ({"mode":"wall"},{"command":"timeline-only and recalculate"}):
            with self.assertRaises(ValueError):
                self.run_command(**changes)


if __name__ == "__main__":
    unittest.main()
