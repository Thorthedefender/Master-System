import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from services.fabric import msc_completed_candidate_reuse as r

class CompletedReuseTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup)
        self.path=Path(directory.name)/"fixture.db"
        self.con=sqlite3.connect(self.path);self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE evidence(value INTEGER)");self.con.commit()
        self.calls=0
        self.engine=SimpleNamespace(db_path=self.path,fabric=None,logic=None,memory=None,world=None)
        self.addCleanup(r.discard,self.engine)
        for name,value in (("current_cache_grant","grant-one"),("completed_reuse_requested",True),("current_domain_scope",("server_integrated",None)),("current_context",SimpleNamespace(run_id="request"))):
            p=patch.object(r,name,return_value=value);p.start();self.addCleanup(p.stop)
        p=patch.object(r,"validate_result");self.verify=p.start();self.addCleanup(p.stop)
    def run_once(self,goal="review",observations=None):
        @r.reuse_completed("core")
        def run(engine,**inputs):
            self.calls+=1
            return {"ok":True,"cycle":{"cycle_id":str(self.calls),"runtime_context":{"run_id":"original"}}}
        return run(self.engine,goal=goal,observations=observations)
    def test_complete_result_reused_without_repeat(self):
        first=self.run_once();second=self.run_once()
        self.assertEqual(first["cycle"],second["cycle"])
        self.assertEqual(self.calls,1)
        self.assertFalse(second["completed_candidate_reuse"]["new_cycle_created"])
    def test_new_evidence_commit_recomputes(self):
        self.run_once();self.con.execute("INSERT INTO evidence VALUES(1)");self.con.commit()
        self.run_once();self.assertEqual(self.calls,2)
    def test_grant_and_request_change_recompute(self):
        self.run_once()
        with patch.object(r,"current_cache_grant",return_value="grant-two"):self.run_once()
        self.run_once(goal="different")
        self.assertEqual(self.calls,3)
    def test_opt_in_required_and_time_sensitive_excluded(self):
        with patch.object(r,"completed_reuse_requested",return_value=False):
            self.run_once();self.run_once()
        self.run_once(observations={"plan_timing":{}});self.run_once(observations={"plan_timing":{}})
        self.assertEqual(self.calls,4)
    def test_ttl_is_not_extended(self):
        with patch.object(r.time,"monotonic",return_value=1):self.run_once()
        with patch.object(r.time,"monotonic",return_value=10):self.run_once()
        with patch.object(r.time,"monotonic",return_value=11):self.run_once()
        self.assertEqual(self.calls,2)
    def test_source_validation_failure_recomputes(self):
        self.run_once()
        self.verify.side_effect=ValueError("stale")
        self.run_once();self.assertEqual(self.calls,2)
    def test_returned_object_is_detached(self):
        a=self.run_once();a["cycle"]["cycle_id"]="changed"
        self.assertEqual(self.run_once()["cycle"]["cycle_id"],"1")
    def test_readonly_watcher_detects_file_replacement(self):
        watch=r.Watch([self.path]);self.addCleanup(watch.close)
        other=self.path.with_suffix(".old")
        self.path.rename(other)
        with sqlite3.connect(self.path) as con:con.execute("CREATE TABLE replacement(x)")
        with self.assertRaises(ValueError):watch.version()
    def test_revoked_opt_in_does_not_dispatch_fresh_cycle(self):
        self.run_once()
        with patch.object(r,"current_cache_grant",return_value=None):
            with self.assertRaises(PermissionError):self.run_once()
        self.assertEqual(self.calls,1)
    def test_nested_core_is_not_reused_inside_fresh_executive(self):
        self.run_once()
        owner=SimpleNamespace(cycle_engine=self.engine,attention_store=None)
        self.addCleanup(r.discard,owner)
        @r.reuse_completed("executive")
        def executive(owner,**inputs):
            return self.run_once()
        first=executive(owner,goal="review")
        self.assertEqual(self.calls,2)
        second=executive(owner,goal="review")
        self.assertEqual(self.calls,2)
        self.assertEqual(first["cycle"],second["cycle"])
        self.assertEqual(second["completed_candidate_reuse"]["lane"],"executive")
