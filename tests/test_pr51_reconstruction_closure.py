"""PR37-038: evidence-only preview against disposable health records.
No reconstruction, live records, actual HTTP, authority or restoration.
"""
import ast
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_master_reconstruction import preview, RECONSTRUCTION_GRANTS, MAX_CHECKS
from services.system.msc_master_startup_migrations import BASE, apply_startup_migrations

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "fixture-only-reconstruction-token-synthetic"
HEADER = "Bearer "+TOKEN
ENV = {RECONSTRUCTION_GRANTS:json.dumps([{
    "token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),"lanes":["health"]}])}
MARKER = "synthetic-private-health-detail"


class ReconstructionClosureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/"master.db"
        apply_startup_migrations(self.path,(BASE,),allow_create=True)

    def parent(self, run, status, summary):
        with closing(sqlite3.connect(self.path)) as con,con:
            con.execute("INSERT INTO health_runs VALUES (?,?,?,?,?)",
                        (run,MARKER,status,summary,37))

    def checks(self, rows):
        with closing(sqlite3.connect(self.path)) as con,con:
            con.executemany("INSERT INTO health_checks VALUES (?,?,?,?,?,?,?,?,?)",
                            ((key,run,MARKER,"fixture-name",status,"critical",MARKER,MARKER,evidence)
                             for key,run,status,evidence in rows))

    def report(self, run="r"):
        before = self.path.read_bytes()
        result = preview(self.path,HEADER,"run_id="+run,environ=ENV)
        self.assertEqual(self.path.read_bytes(),before)
        self.assertFalse(result["reconstruction_performed"])
        self.assertFalse(result["writes_supported"])
        self.assertFalse(result["grants_authority"])
        self.assertFalse(result["candidate"]["historical_completeness_verified"])
        self.assertFalse(result["correction_receipt"]["persisted"])
        self.assertFalse(result["correction_receipt"]["authenticity_verified"])
        self.assertIsNone(result["candidate"]["original_created_at"])
        self.assertIsNone(result["candidate"]["original_duration_ms"])
        self.assertNotIn(MARKER,repr(result))
        return result

    def test_consistent_parent_is_only_consistent_existing_evidence(self):
        self.parent("r","degraded",json.dumps({"checks":2,"passed":1,"warnings":1,"failures":0}))
        self.checks([("a","r","pass","{}"),("b","r","warn","{}")])
        result = self.report()
        self.assertEqual(result["status"],"consistent_existing_evidence")
        self.assertEqual(result["candidate"]["original_status"],"degraded")
        self.assertEqual(result["gaps"],[])
        self.assertEqual(result["source_count"],2)
        self.assertTrue(result["review_required"])
        self.assertEqual(result,self.report())

    def test_invalid_parent_held_with_surviving_checks_only(self):
        self.parent("r","healthy","[]")
        self.checks([("a","r","pass","{}")])
        result = self.report()
        self.assertEqual(result["parent_state"],"held")
        self.assertEqual(result["status"],"partial_evidence")
        self.assertIn("original_run_held",result["gaps"])
        self.assertEqual(result["candidate"]["summary"],{"checks":1,"passed":1,"warnings":0,"failures":0})
        self.assertIsNone(result["candidate"]["original_status"])

    def test_no_checks_even_existing_empty_summary_is_unknown(self):
        self.parent("r","healthy",json.dumps({"checks":0,"passed":0,"warnings":0,"failures":0}))
        result = self.report()
        self.assertEqual(result["status"],"unknown")
        self.assertIsNone(result["candidate"]["summary"])
        self.assertIsNone(result["candidate"]["original_status"])
        self.assertIn("no_surviving_checks",result["gaps"])

    def test_budget_bound_never_implies_historical_completeness(self):
        n = MAX_CHECKS+1
        self.parent("r","healthy",json.dumps({"checks":n,"passed":n,"warnings":0,"failures":0}))
        self.checks([(f"c{i:04d}","r","pass","{}") for i in range(n)])
        result = self.report()
        self.assertEqual(result["source_count"],MAX_CHECKS)
        self.assertEqual(len(result["sources"]),MAX_CHECKS)
        self.assertIn("check_budget_exceeded",result["gaps"])
        self.assertEqual(result["status"],"partial_evidence")
        self.assertIsNone(result["candidate"]["original_status"])

    def test_unrelated_scope_excluded_and_receipt_reflects_changed_evidence(self):
        self.checks([("a","r","pass","{}"),("b","other","fail","{}")])
        one = self.report()
        self.assertEqual(one["source_count"],1)
        self.assertEqual(one["candidate"]["summary"],{"checks":1,"passed":1,"warnings":0,"failures":0})
        with closing(sqlite3.connect(self.path)) as con,con:
            con.execute("UPDATE health_checks SET status='warn' WHERE id='a'")
        two = self.report()
        self.assertNotEqual(one["correction_receipt"]["digest"],two["correction_receipt"]["digest"])
        self.assertEqual(two["candidate"]["summary"],{"checks":1,"passed":0,"warnings":1,"failures":0})
        self.assertIsNone(two["candidate"]["original_status"])

    def test_source_read_only_preview_route_and_inherited_handlers(self):
        base = ast.parse((ROOT/"server.py").read_text())
        branches = [n for n in ast.walk(base) if isinstance(n,ast.If)]
        route = next(n for n in branches if ast.unparse(n.test)=="u.path == RECONSTRUCTION_PATH")
        self.assertTrue(any(isinstance(n,ast.Call) and ast.unparse(n.func)=="reconstruction_http"
                            for n in ast.walk(route)))
        fallback = next(n for n in branches if ast.unparse(n.test)=="path == RECONSTRUCTION_PATH")
        self.assertIn("reconstruction_preview_only",ast.unparse(fallback))
        self.assertIn("405",ast.unparse(fallback))
        for name in ("server_integrated.py","server_attention_integrated.py","server_runtime.py"):
            tree = ast.parse((ROOT/name).read_text())
            self.assertTrue(any(isinstance(n,ast.Return) and n.value is not None
                                and ast.unparse(n.value)=="super().do_GET()" for n in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main()
