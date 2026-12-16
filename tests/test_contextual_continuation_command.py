"""CAP-018 strict continuation source/scope fixtures (not a GitHub workflow)."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from services.system.msc_contextual_continuation_command import (
    execute_contextual_continuation_command,
)


class Store:
    def __init__(self,path):
        self.path=path
        with self.connect() as con:
            con.executescript("""
              CREATE TABLE relations(relation_id TEXT PRIMARY KEY);
              INSERT INTO relations VALUES('r-1');
              CREATE TABLE evidence_events(
                event_id TEXT PRIMARY KEY,relation_id TEXT,ingest_sequence INTEGER,
                source_kind TEXT,source_ref TEXT,source_revision_id TEXT,
                evidence_unit_id TEXT,event_origin TEXT,source_tier TEXT,
                runtime_eligible INTEGER,event_time TEXT,
                available_to_engine_at TEXT,ingested_at TEXT,
                supersedes_event_id TEXT
              );
            """)
    def connect(self):
        con=sqlite3.connect(self.path);con.row_factory=sqlite3.Row;return con
    def get_relation(self,relation_id):
        if relation_id!="r-1":raise KeyError(relation_id)
        return {"relation_id":relation_id}


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.store=Store(str(Path(t.name)/"context.db"))
        self.common=dict(relation_id="r-1",scope_id="thread-1",scope_role="review",
                         store=self.store)
        self.pin_args=dict(command="pin continuation context",mode="pin",
                           request_id="req-1",source_event_id="ev-1",
                           prior_task="inspect native evidence",
                           next_step="review remaining source links",confirm_pin=True)
        self.event()
    def event(self,eid="ev-1",relation="r-1",newer=None,
              event_time="2026-10-18T09:00:00-05:00",
              available="2026-10-18T09:05:00-05:00",
              ingested="2026-10-18T09:06:00-05:00"):
        with self.store.connect() as con:
            con.execute("INSERT INTO evidence_events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (eid,relation,1,"source","private/path","rev","unit",
                         "native","tier1",1,event_time,available,ingested,newer))
    def pin(self,**over):
        return execute_contextual_continuation_command(
            **{**self.common,**self.pin_args,**over})
    def resolve(self,context_id,**over):
        return execute_contextual_continuation_command(
            **{**self.common,"command":"continue","mode":"resolve",
               "context_id":context_id,**over})
    def test_confirmed_pin_and_resolve(self):
        created=self.pin()
        self.assertFalse(created["prior_task_or_next_step_returned"])
        result=self.resolve(created["context_id"])
        self.assertEqual(result["status"],"BOUNDED_OWNER_DECLARED_CONTINUATION_REVIEW")
        self.assertEqual(result["suggested_next_step"],"review remaining source links")
        self.assertFalse(result["continuation_auto_executed"])
    def test_missing_scope_not_implicitly_selected(self):
        created=self.pin()
        r=self.resolve(created["context_id"],scope_id="thread-2")
        self.assertEqual(r["status"],"CONTEXT_REQUIRED_OR_SCOPE_MISMATCH")
    def test_cross_role_rejected_as_unknown(self):
        created=self.pin()
        r=self.resolve(created["context_id"],scope_role="other")
        self.assertIsNone(r["suggested_next_step"])
    def test_idempotent_pin_returns_same_id(self):
        a=self.pin();b=self.pin()
        self.assertEqual(a["context_id"],b["context_id"])
        self.assertTrue(b["deduplicated"])
    def test_same_request_new_text_conflict(self):
        self.pin()
        with self.assertRaises(ValueError):
            self.pin(next_step="changed task")
    def test_not_auto_choose_latest_without_context_id(self):
        self.pin()
        with self.assertRaises(ValueError):
            self.resolve(None)
    def test_missing_event_fails_pin(self):
        with self.assertRaises(ValueError):
            self.pin(source_event_id="unknown")
    def test_cross_relation_event_fails_pin(self):
        self.event(eid="other-event",relation="r-other")
        with self.assertRaises(ValueError):
            self.pin(source_event_id="other-event")
    def test_invalid_event_time_rejected(self):
        self.event(eid="invalid",event_time="yesterday")
        with self.assertRaises(ValueError):
            self.pin(source_event_id="invalid")
    def test_requires_true_boolean_acknowledgment(self):
        for v in (False,None,1,"true"):
            with self.subTest(v=v),self.assertRaises(PermissionError):
                self.pin(confirm_pin=v)
    def test_wrong_pin_command_rejected(self):
        with self.assertRaises(ValueError):
            self.pin(command="continue")
    def test_wrong_resolve_command_rejected(self):
        a=self.pin()
        with self.assertRaises(ValueError):
            self.resolve(a["context_id"],command="recalibrate")
    def test_resolve_rejects_pin_fields(self):
        a=self.pin()
        with self.assertRaises(ValueError):
            self.resolve(a["context_id"],prior_task="changed")
    def test_pinned_row_append_only(self):
        a=self.pin()
        with self.store.connect() as con:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("DELETE FROM cap018_continuation_context WHERE context_id=?",
                            (a["context_id"],))
    def test_tampering_detected(self):
        a=self.pin()
        with self.store.connect() as con:
            con.execute("DROP TRIGGER cap018_context_no_update")
            con.execute("UPDATE cap018_continuation_context SET payload_sha256='wrong'"
                        " WHERE context_id=?",(a["context_id"],))
        with self.assertRaises(RuntimeError):
            self.resolve(a["context_id"])
    def test_superseded_anchor_blocked_at_resolution(self):
        a=self.pin()
        self.event(eid="ev-new",newer="ev-1")
        r=self.resolve(a["context_id"])
        self.assertEqual(r["status"],"CONTEXT_STALE_OR_SOURCE_SUPERSEDED")
        self.assertIsNone(r["suggested_next_step"])
    def test_source_metadata_changed_blocks_resolution(self):
        a=self.pin()
        with self.store.connect() as con:
            con.execute("UPDATE evidence_events SET source_revision_id='rev-2'"
                        " WHERE event_id='ev-1'")
        r=self.resolve(a["context_id"])
        self.assertEqual(r["status"],"CONTEXT_STALE_OR_SOURCE_SUPERSEDED")
    def test_resolve_without_prior_pin_read_only(self):
        r=self.resolve("cap018-context-missing")
        self.assertEqual(r["status"],"CONTEXT_REQUIRED_OR_SCOPE_MISMATCH")
        with self.store.connect() as con:
            self.assertIsNone(con.execute("SELECT 1 FROM sqlite_master"
              " WHERE name='cap018_continuation_context'").fetchone())
    def test_long_note_rejected(self):
        with self.assertRaises(ValueError):
            self.pin(next_step="x"*4097)
    def test_event_anchors_not_evidence_credit(self):
        a=self.pin();r=self.resolve(a["context_id"])
        self.assertFalse(r["stored_note_is_independent_evidence"])
        self.assertFalse(r["chat_scope_authenticated_by_platform"])
        self.assertFalse(r["authority"] if "authority" in r else r["live_formal_wall_or_eod_modified"])


if __name__ == "__main__":
    unittest.main()
