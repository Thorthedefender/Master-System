import unittest
from services.fabric.msc_replay_cache import cache_scope,verified_outcome,receipt,verify_cycle_cache

def context(run="run"):
    return {"run_id":run,"grants_authority":False,"project":"legacy-shared"}

INPUT={"goal":"review","observations":{"x":1},"constraints":["hold"]}

class ReplayCacheTests(unittest.TestCase):
    def setUp(self):
        self.calls=0
    def compute(self,s):
        self.calls+=1
        return {"facts":dict(s)}
    def test_exact_snapshot_reuse_and_detached_value(self):
        with cache_scope(INPUT,context(),True):
            a=verified_outcome({"x":1},self.compute)
            a["facts"]["x"]=99
            self.assertEqual(verified_outcome({"x":1},self.compute),{"facts":{"x":1}})
        self.assertEqual(self.calls,1)
    def test_changed_evidence_or_policy_recomputes(self):
        with cache_scope(INPUT,context(),True):
            for snapshot in ({"x":1,"blocked":[]},{"x":2,"blocked":[]},{"x":2,"blocked":["x"]}):
                verified_outcome(snapshot,self.compute)
        self.assertEqual(self.calls,3)
    def test_nested_same_run_reuses_but_new_run_never_reuses(self):
        with cache_scope(INPUT,context(),True):
            verified_outcome({"x":1},self.compute)
            with cache_scope(INPUT,context(),True):
                verified_outcome({"x":1},self.compute)
        with cache_scope(INPUT,context("other"),True):
            verified_outcome({"x":1},self.compute)
        self.assertEqual(self.calls,2)
    def test_changed_scope_or_constraint_denied(self):
        with cache_scope(INPUT,context(),True):
            for inputs,scoped in (({**INPUT,"constraints":[]},True),(INPUT,False)):
                with self.assertRaises(ValueError):
                    with cache_scope(inputs,context(),scoped):
                        pass
    def test_entry_limit_evicts_oldest(self):
        with cache_scope(INPUT,context(),True):
            for i in range(5):
                verified_outcome({"x":i},self.compute)
            verified_outcome({"x":0},self.compute)
        self.assertEqual(self.calls,6)
    def test_failure_not_cached(self):
        def fail(s):
            raise ValueError("failure")
        with cache_scope(INPUT,context(),True):
            with self.assertRaises(ValueError):
                verified_outcome({"x":1},fail)
            self.assertEqual(verified_outcome({"x":1},self.compute),{"facts":{"x":1}})
        self.assertEqual(self.calls,1)
    def test_receipt_binds_request_and_scope(self):
        c={**INPUT,"runtime_context":context(),"context_manifest":{"scope_admission_checked":True},
            "evidence":{"replay_cache_policy":receipt(INPUT,context(),True)}}
        verify_cycle_cache(c)
        c["context_manifest"]["scope_admission_checked"]=False
        with self.assertRaises(ValueError):
            verify_cycle_cache(c)
