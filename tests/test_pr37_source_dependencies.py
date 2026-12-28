import unittest
from types import SimpleNamespace
from services.fabric.msc_source_dependencies import index,validate_current,verify_current_cycle,digest
from services.fabric.msc_context_manifest import ContextHold
from services.fabric.msc_replay_cache import cache_scope,verified_outcome,bind_dependencies

def fixture():
    state={"memory":True,"association":True,"revision":1,"rules":[]}
    engine=SimpleNamespace(memory=SimpleNamespace(recheck_context_records=lambda *_:state["memory"]),
        fabric=SimpleNamespace(recheck_context_associations=lambda *_:state["association"]),
        world=SimpleNamespace(state=lambda **_:{"snapshot":{"revision":state["revision"]},"entities":[]}),
        logic=SimpleNamespace(rules=lambda:state["rules"]))
    args={"goal":"review","memory":{"items":[{"memory_id":"m"}]},
        "reasoning":{"associations":[{"memory_id":"a"}]},
        "world":{"snapshot":{"revision":1},"relevant_entities":[]},
        "logical":{"rule_set_projection":{"sha256":digest([])}}}
    return engine,state,args

class SourceDependencyTests(unittest.TestCase):
    def test_exact_native_dependency_index(self):
        engine,state,args=fixture()
        self.assertEqual(len(index(**args)["dependencies"]),2)
        validate_current(engine,**args)
    def test_memory_withdrawal_holds(self):
        engine,state,args=fixture()
        state["memory"]=False
        with self.assertRaises(ContextHold):
            validate_current(engine,**args)
    def test_association_withdrawal_holds(self):
        engine,state,args=fixture()
        state["association"]=False
        with self.assertRaises(ContextHold):
            validate_current(engine,**args)
    def test_world_revision_change_holds(self):
        engine,state,args=fixture()
        state["revision"]=2
        with self.assertRaises(ContextHold):
            validate_current(engine,**args)
    def test_rule_revision_change_holds(self):
        engine,state,args=fixture()
        state["rules"]=[{"rule_id":"r","priority":1}]
        with self.assertRaises(ContextHold):
            validate_current(engine,**args)
    def test_cache_hit_rechecks_and_invalidates(self):
        engine,state,args=fixture()
        calls=[]
        def compute(s):
            calls.append(s)
            return {"facts":s}
        with cache_scope({"goal":"review"},{"run_id":"run","grants_authority":False},True):
            bind_dependencies(index(**args),lambda:validate_current(engine,**args))
            verified_outcome({"x":1},compute)
            state["memory"]=False
            with self.assertRaises(ContextHold):
                verified_outcome({"x":1},compute)
            state["memory"]=True
            with self.assertRaises(ContextHold):
                verified_outcome({"x":1},compute)
        self.assertEqual(len(calls),1)
    def test_committed_withdrawal_evicts_shared_rule_entries(self):
        from services.fabric import msc_replay_cache as cache
        cache.evict_shared()
        self.addCleanup(cache.evict_shared)
        cache.shared_put("fixture",b'{"facts":{}}')
        self.assertIsNotNone(cache.shared_get("fixture"))
        cache.evict_shared()
        self.assertIsNone(cache.shared_get("fixture"))
    def test_inflight_cache_publication_cannot_repopulate_after_eviction(self):
        from services.fabric import msc_replay_cache as cache
        cache.evict_shared()
        self.addCleanup(cache.evict_shared)
        old=cache.shared_epoch()
        cache.evict_shared()
        cache.shared_put("old",b'{"facts":{}}',epoch=old)
        self.assertIsNone(cache.shared_get("old"))
        cache.shared_put("new",b'{"facts":{}}',epoch=cache.shared_epoch())
        self.assertIsNotNone(cache.shared_get("new"))
    def test_dependency_receipt_tamper_holds(self):
        engine,state,args=fixture()
        cycle={"goal":args["goal"],"memory_recall":args["memory"],"world_context":args["world"],
            "associative_reasoning":args["reasoning"],"logic":args["logical"],
            "evidence":{"source_dependencies":index(**args)}}
        verify_current_cycle(engine,cycle)
        cycle["evidence"]["source_dependencies"]["dependencies"].clear()
        with self.assertRaises(ContextHold):
            verify_current_cycle(engine,cycle)
