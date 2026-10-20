"""CAP-016 isolated SQLite fixture checks; no GH Actions executed."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.system.msc_bias_challenge_command import execute_bias_challenge_command


class Store:
    def __init__(self,path):
        self.path=path
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE relations (relation_id TEXT PRIMARY KEY);
                INSERT INTO relations VALUES ('rel-1');
                CREATE TABLE evidence_events (
                    event_id TEXT PRIMARY KEY,relation_id TEXT NOT NULL,
                    ingest_sequence INTEGER,source_kind TEXT,source_ref TEXT,
                    source_revision_id TEXT,evidence_unit_id TEXT,event_origin TEXT,
                    source_tier TEXT,runtime_eligible INTEGER,modality TEXT,
                    event_time TEXT,available_to_engine_at TEXT,ingested_at TEXT,
                    supersedes_event_id TEXT
                );
            """)
    def connect(self):
        con=sqlite3.connect(self.path)
        con.row_factory=sqlite3.Row
        return con
    def get_relation(self,relation_id):
        if relation_id!="rel-1":raise KeyError(relation_id)
        return {"relation_id":relation_id}


class BiasChallengeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Store(str(Path(tmp.name)/"bias.db"))
        self.kw=dict(command="I'm biased",relation_id="rel-1",
                     claim="This proves their intention.",support_event_ids=[],
                     challenge_event_ids=[],knowledge_cutoff=None,store=self.store)
    def call(self,**changes):
        return execute_bias_challenge_command(**{**self.kw,**changes})
    def event(self,event_id="ev-1",relation_id="rel-1",source_ref="packet",
              available="2026-10-18T09:10:00-05:00",ingested="2026-10-18T09:11:00-05:00",
              event_time="2026-10-18T09:00:00-05:00"):
        with self.store.connect() as con:
            con.execute("INSERT INTO evidence_events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (event_id,relation_id,1,"capture",source_ref,"rev","unit","native",
                         "tier1",1,"chat",event_time,available,ingested,None))
    def test_no_evidence_no_verdict(self):
        r=self.call()
        self.assertIsNone(r["fact_vs_interpretation"]["independently_observed_fact_verdict"])
        self.assertFalse(r["bias_diagnosed"])
        self.assertEqual(r["candidate_evidence"]["eligible_support_count"],0)
    def test_command_aliases(self):
        for command in ("I'm biased","I’m biased","am I biased","challenge my read",
                        "challenge my interpretation"):
            with self.subTest(command=command):
                self.assertTrue(self.call(command=command)["ok"])
    def test_broad_command_rejected(self):
        with self.assertRaises(ValueError):self.call(command="challenge and recalibrate")
    def test_claim_validation(self):
        for claim in ("", "x"*4097):
            with self.subTest(claim=claim[:12]),self.assertRaises(ValueError):
                self.call(claim=claim)
    def test_event_ids_validate_limit_type_and_duplicates(self):
        for ids in ("ev",["ev-1"]*2,["a"]*13,["bad space"]):
            with self.subTest(ids=str(ids)[:15]),self.assertRaises(ValueError):
                self.call(support_event_ids=ids)
    def test_event_cannot_be_both_roles(self):
        with self.assertRaises(ValueError):
            self.call(support_event_ids=["ev-1"],challenge_event_ids=["ev-1"])
    def test_no_cross_relation_event_exposure(self):
        self.event(relation_id="other")
        with self.assertRaises(ValueError):self.call(support_event_ids=["ev-1"])
    def test_valid_event_metadata_not_its_semantics(self):
        self.event()
        r=self.call(support_event_ids=["ev-1"])
        self.assertEqual(r["candidate_evidence"]["eligible_support_count"],1)
        self.assertFalse(r["candidate_evidence"]["support_candidacy_verified"])
        self.assertNotIn("packet",str(r["candidate_evidence"]))
    def test_cutoff_excludes_unavailable(self):
        self.event(available="2026-10-20T09:00:00-05:00")
        r=self.call(support_event_ids=["ev-1"],knowledge_cutoff="2026-10-19T09:00:00-05:00")
        self.assertEqual(r["candidate_evidence"]["eligible_support_count"],0)
        self.assertEqual(r["candidate_evidence"]["withheld"][0]["reason"],
                         "NOT_KNOWABLE_AT_REQUESTED_CUTOFF")
    def test_cutoff_excludes_late_ingest(self):
        self.event(ingested="2026-10-20T09:00:00-05:00")
        r=self.call(challenge_event_ids=["ev-1"],knowledge_cutoff="2026-10-19T09:00:00-05:00")
        self.assertEqual(r["candidate_evidence"]["eligible_challenge_count"],0)
    def test_naive_cutoff_rejected(self):
        with self.assertRaises(ValueError):
            self.call(knowledge_cutoff="2026-10-19")
    def test_bad_source_clock_withheld(self):
        self.event(event_time="yesterday")
        r=self.call(support_event_ids=["ev-1"])
        self.assertEqual(r["candidate_evidence"]["withheld"][0]["reason"],
                         "SOURCE_CLOCK_UNRESOLVED")
    def test_duplicate_sources_not_independent(self):
        self.event("ev-1",source_ref="packet")
        self.event("ev-2",source_ref="packet")
        r=self.call(support_event_ids=["ev-1","ev-2"])
        self.assertEqual(r["candidate_evidence"]["distinct_source_lineage_count"],1)
        self.assertEqual(r["candidate_evidence"]["repeated_source_lineage_count"],1)
    def test_cross_side_same_source_signaled(self):
        self.event("ev-1",source_ref="packet")
        self.event("ev-2",source_ref="packet")
        r=self.call(support_event_ids=["ev-1"],challenge_event_ids=["ev-2"])
        self.assertEqual(len(r["candidate_evidence"]["overlapping_source_lineage_sha256"]),1)
        self.assertFalse(r["candidate_evidence"]["contradiction_verified"])
    def test_no_engine_writes(self):
        self.event()
        before=self.store.connect()
        before_count=before.execute("SELECT COUNT(*) FROM evidence_events").fetchone()[0]
        before.close()
        r=self.call(support_event_ids=["ev-1"])
        with self.store.connect() as con:
            after_count=con.execute("SELECT COUNT(*) FROM evidence_events").fetchone()[0]
            other_tables=con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        self.assertEqual(before_count,after_count)
        self.assertEqual(len(other_tables),2)
        self.assertTrue(r["authority"]["read_only"])
    def test_unknowns_preserved_not_absence(self):
        r=self.call()
        self.assertFalse(r["authority"]["absence_of_evidence_is_evidence_of_absence"])
        self.assertTrue(r["candidate_evidence"]["native_inventory_complete"] is False)
        self.assertTrue(all(x["verdict"]=="NOT_DETERMINED" for x in r["challenge_directions"]))


if __name__ == "__main__":
    unittest.main()
