"""CAP-017 isolated provenance fixture tests. No GitHub Actions run."""
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from services.system.msc_source_trace_command import execute_source_trace_command


class Store:
    def __init__(self,path):
        self.path=path
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE relations(relation_id TEXT PRIMARY KEY);
                INSERT INTO relations VALUES('rel-1');
                CREATE TABLE evidence_events(
                  event_id TEXT PRIMARY KEY,relation_id TEXT,
                  ingest_sequence INTEGER,source_kind TEXT,source_ref TEXT,
                  source_revision_id TEXT,evidence_unit_id TEXT,event_origin TEXT,
                  source_tier TEXT,runtime_eligible INTEGER,modality TEXT,
                  event_time TEXT,available_to_engine_at TEXT,ingested_at TEXT,
                  supersedes_event_id TEXT
                );
                CREATE TABLE evidence_text_payloads(
                  text_payload_id TEXT PRIMARY KEY,relation_id TEXT,event_id TEXT,
                  raw_text TEXT,raw_text_sha256 TEXT,utf8_byte_length INTEGER,
                  normalized_text TEXT,normalized_text_sha256 TEXT
                );
                CREATE TABLE derived_decisions(
                  decision_id TEXT PRIMARY KEY,relation_id TEXT,event_id TEXT,
                  engine TEXT,decision_kind TEXT,version INTEGER,source_tier TEXT,
                  model_epoch TEXT,record_schema TEXT,decision_schema TEXT,
                  architecture_version TEXT,record_fingerprint TEXT,
                  decision_json TEXT,source_json TEXT,prestate_json TEXT,
                  accepted INTEGER,active INTEGER,supersedes_decision_id TEXT,
                  superseded_by_decision_id TEXT,created_at TEXT
                );
                CREATE TABLE user_corrections(
                  correction_id TEXT,relation_id TEXT,correction_event_id TEXT,
                  target_event_id TEXT,target_decision_id TEXT,derived_decision_id TEXT,
                  status TEXT,created_at TEXT
                );
                CREATE TABLE evidence_text_correction_sequences(
                  sequence_id TEXT,relation_id TEXT,original_event_id TEXT,
                  correction_event_id TEXT,classification TEXT,
                  interpretation_status TEXT,created_at TEXT
                );
            """)
    def connect(self):
        c=sqlite3.connect(self.path);c.row_factory=sqlite3.Row;return c
    def get_relation(self,relation_id):
        if relation_id!="rel-1":raise KeyError(relation_id)
        return {"relation_id":relation_id}


class SourceTraceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=Store(str(Path(tmp.name)/"source.db"))
        self.kw=dict(command="where did that come from?",relation_id="rel-1",
                     claim="They definitely intended that",target_kind="event",
                     target_id="ev-1",knowledge_cutoff=None,store=self.store)
    def call(self,**kw):
        return execute_source_trace_command(**{**self.kw,**kw})
    def event(self,relation="rel-1",available="2026-10-18T09:05:00-05:00",
              ingested="2026-10-18T09:06:00-05:00",event_time="2026-10-18T09:00:00-05:00"):
        with self.store.connect() as c:
            c.execute("INSERT INTO evidence_events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      ("ev-1",relation,1,"capture","private/packet","rev","unit",
                       "native","tier1",1,"chat",event_time,available,ingested,None))
    def text(self,raw="private source",digest=None):
        with self.store.connect() as c:
            c.execute("INSERT INTO evidence_text_payloads VALUES(?,?,?,?,?,?,?,?)",
                      ("tx-1","rel-1","ev-1",raw,
                       digest or hashlib.sha256(raw.encode()).hexdigest(),
                       len(raw.encode()),None,None))
    def decision(self,event_id="ev-1",date="2026-10-18T09:07:00-05:00"):
        with self.store.connect() as c:
            c.execute("INSERT INTO derived_decisions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      ("dec-1","rel-1",event_id,"historian","claim",1,"tier1",
                       "epoch","schema","decision-schema","arch","fingerprint",
                       '{"redacted":true}','{}','{}',1,1,None,None,date))
    def test_aliases(self):
        self.event()
        for command in ("where did that come from?", "source it","show source","trace source"):
            with self.subTest(command=command):
                self.assertTrue(self.call(command=command)["ok"])
    def test_unrecognized_command_rejected(self):
        with self.assertRaises(ValueError):self.call(command="source and correct")
    def test_missing_target_rejected(self):
        with self.assertRaises(ValueError):self.call()
    def test_wrong_relation_cannot_leak(self):
        self.event(relation="other")
        with self.assertRaises(ValueError):self.call()
    def test_claim_length_enforced(self):
        with self.assertRaises(ValueError):self.call(claim="x"*4097)
    def test_kind_enforced(self):
        with self.assertRaises(ValueError):self.call(target_kind="dashboard")
    def test_event_with_no_raw_text_unverified(self):
        self.event();r=self.call()
        self.assertEqual(r["text_payload_integrity"]["status"],"NATIVE_EXACT_TEXT_NOT_STORED_FOR_EVENT")
        self.assertFalse(r["claim_proved_by_source"])
    def test_native_text_hash_verification_does_not_prove_claim(self):
        self.event();self.text();r=self.call()
        self.assertTrue(r["text_payload_integrity"]["raw_text_hash_verified"])
        self.assertFalse(r["claim_proved_by_source"])
        self.assertNotIn("private source",str(r))
        self.assertNotIn("private/packet",str(r))
    def test_modified_stored_text_rejected(self):
        self.event();self.text(digest="wrong")
        r=self.call()
        self.assertFalse(r["text_payload_integrity"]["raw_text_hash_verified"])
        self.assertEqual(r["source_integrity_status"],
                         "INSUFFICIENT_OR_CONFLICTING_SOURCE_HASH_EVIDENCE")
    def test_target_decision_metadata_hash_without_semantic_claim(self):
        self.event();self.decision()
        r=self.call(target_kind="decision",target_id="dec-1")
        self.assertEqual(r["native_derived_decision_reference"]["event_id"],"ev-1")
        self.assertFalse(r["native_derived_decision_reference"]["record_fingerprint_recomputed_and_verified"])
    def test_decision_with_no_event_keeps_unlinked(self):
        self.decision(event_id=None)
        r=self.call(target_kind="decision",target_id="dec-1")
        self.assertIsNone(r["native_event_provenance"])
    def test_event_cutoff_excludes_future_availability(self):
        self.event(available="2026-10-20T09:00:00-05:00")
        r=self.call(knowledge_cutoff="2026-10-19T09:00:00-05:00")
        self.assertEqual(r["status"],"SOURCE_PROVENANCE_WITHHELD")
        self.assertIsNone(r["native_event_provenance"])
    def test_event_cutoff_excludes_late_ingestion(self):
        self.event(ingested="2026-10-20T09:00:00-05:00")
        r=self.call(knowledge_cutoff="2026-10-19T09:00:00-05:00")
        self.assertEqual(r["reason"],"EVENT_NOT_KNOWABLE_AT_CUTOFF")
    def test_invalid_event_clock_withheld(self):
        self.event(event_time="yesterday")
        r=self.call()
        self.assertEqual(r["reason"],"EVENT_SOURCE_CLOCK_UNRESOLVED")
    def test_naive_cutoff_rejected(self):
        with self.assertRaises(ValueError):self.call(knowledge_cutoff="2026-10-19")
    def test_future_decision_withheld(self):
        self.event();self.decision(date="2026-10-20T09:00:00-05:00")
        r=self.call(target_kind="decision",target_id="dec-1",
                    knowledge_cutoff="2026-10-19T09:00:00-05:00")
        self.assertEqual(r["reason"],"DECISION_NOT_KNOWABLE_AT_CUTOFF")
    def test_existing_correction_lineage_no_write(self):
        self.event()
        with self.store.connect() as c:
            c.execute("INSERT INTO user_corrections VALUES (?,?,?,?,?,?,?,?)",
                      ("cor-1","rel-1","ev-cor","ev-1",None,None,"reviewed",
                       "2026-10-18T10:00:00-05:00"))
        r=self.call()
        self.assertEqual(len(r["existing_correction_lineage"]["user_corrections"]),1)
        self.assertFalse(r["correction_route"]["auto_invoke"])
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM user_corrections").fetchone()[0],1)
    def test_consumer_provenance_not_decision_truth(self):
        self.event();self.decision();r=self.call()
        self.assertEqual(len(r["native_derived_consumers"]),1)
        self.assertFalse(r["native_derived_consumers"][0]["source_semantics_verified"])
    def test_no_new_tables_or_state_mutation(self):
        self.event();self.text()
        with self.store.connect() as c:
            before=[tuple(x) for x in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        r=self.call()
        with self.store.connect() as c:
            after=[tuple(x) for x in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        self.assertEqual(before,after)
        self.assertTrue(r["authority"]["read_only"])


if __name__ == "__main__":
    unittest.main()
