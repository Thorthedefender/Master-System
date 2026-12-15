"""CAP-011 migration-freeze proposal staging, isolated SQLite fixtures."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from services.system.msc_save_update_integrate_command import execute_save_update_integrate,SCHEMA

class Store:
    def __init__(self,path): self.path=path
    def connect(self):
        c=sqlite3.connect(self.path)
        c.row_factory=sqlite3.Row
        return c
    def get_relation(self,r):
        if r!="r1":raise KeyError(r)
        return {"relation_id":r}

class Tests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.store=Store(str(Path(t.name)/"test.db"))
    def call(self,**kw):
        args=dict(command="Save update and integrate",relation_id="r1",
                  request_id="q1",change_area="model",
                  proposed_change="Retain source-bound model candidate for review",
                  confirm_stage=True,store=self.store)
        args.update(kw)
        return execute_save_update_integrate(**args)
    def test_stage_not_promote(self):
        r=self.call()
        self.assertEqual(r["schema"],SCHEMA)
        self.assertFalse(r["change_applied"])
        self.assertTrue(r["migration_freeze_preserved"])
        self.assertEqual(r["status"],"STAGED_FOR_POST_FREEZE_REVIEW")
    def test_deduplicate_same_request(self):
        self.call()
        self.assertTrue(self.call()["deduplicated"])
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM cap011_migration_freeze_proposals").fetchone()[0],1)
    def test_request_conflict(self):
        self.call()
        with self.assertRaises(ValueError):
            self.call(proposed_change="different")
    def test_request_area_conflict(self):
        self.call()
        with self.assertRaises(ValueError):
            self.call(change_area="architecture")
    def test_reject_no_confirmation(self):
        for v in (False,None,1,"yes"):
            with self.assertRaises(PermissionError):self.call(confirm_stage=v)
    def test_reject_unknown_command(self):
        with self.assertRaises(ValueError):self.call(command="run growth engine")
    def test_reject_missing_relation(self):
        with self.assertRaises(KeyError):self.call(relation_id="other")
    def test_reject_unknown_area(self):
        with self.assertRaises(ValueError):self.call(change_area="consent")
    def test_reject_blank_change(self):
        with self.assertRaises(ValueError):self.call(proposed_change="  ")
    def test_reject_oversized_change(self):
        with self.assertRaises(ValueError):self.call(proposed_change="a"*16385)
    def test_no_private_payload_in_receipt(self):
        phrase="private exact content"
        self.assertNotIn(phrase,str(self.call(proposed_change=phrase)))
    def test_source_is_verbatim(self):
        text="  original source  \n"
        self.call(proposed_change=text)
        with self.store.connect() as c:
            row=c.execute("SELECT proposed_change FROM cap011_migration_freeze_proposals").fetchone()
        self.assertEqual(row[0],text)
    def test_distinct_request_append_only(self):
        self.call()
        self.call(request_id="q2")
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM cap011_migration_freeze_proposals").fetchone()[0],2)
    def test_no_hidden_write_authority(self):
        a=self.call()["authority"]
        self.assertFalse(any(v for k,v in a.items() if k.endswith("_mutated") or k=="deployed_code_changed"))
    def test_route_guard_and_exact_schema(self):
        src=Path("server_runtime.py").read_text(encoding="utf-8")
        start=src.index("    def _relational_post(")
        end=src.index("    def ",start+8)
        sub=src[start:end]
        self.assertIn("if not self._relational_mutation_allowed():",sub)
        self.assertIn('if route == "/api/relational/runtime/save-update-integrate":',sub)
        self.assertIn('{"command","relation_id","request_id","change_area","proposed_change","confirm_stage"}',sub)

if __name__=="__main__":
    unittest.main()
