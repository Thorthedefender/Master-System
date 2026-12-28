import os
import unittest
from unittest.mock import patch
from services.fabric import msc_replay_cache as c
from services.fabric import msc_rule_revision_replay as r
from services.fabric.msc_context_manifest import bind_preflight
from services.fabric.msc_reasoning_request import preflight_http,TOKEN_HASH_ENV
from tests.test_pr37_reasoning_request import body,ENV,TOKEN
from tests.test_pr37_replay_cache import context,INPUT

class CrossRequestCacheTests(unittest.TestCase):
    def setUp(self):
        with c._SHARED_LOCK:c._SHARED.clear()
        self.calls=0
    def compute(self,snapshot):
        self.calls+=1
        return {"facts":snapshot}
    def run_once(self,run,snapshot,dependency="one",namespace="engine",grant=True,guard=lambda:None):
        _,receipt=preflight_http(body(),{"Authorization":"Bearer "+TOKEN},environ=ENV)
        if not grant:receipt["cache_grant_binding"]=None
        with bind_preflight(receipt),c.cache_scope(INPUT,context(run),True):
            c.bind_dependencies({"revision":dependency},guard,namespace=namespace)
            first=c.initial_outcome(snapshot,r.compute)
            verified=c.verified_outcome(snapshot,r.compute)
            self.assertEqual(first,verified)
            c.publish_verified(snapshot,r.compute,verified)
            return verified
    def test_verified_cross_request_reuses_both_pure_computations(self):
        with patch.dict(os.environ,ENV),patch.object(r,"compute",self.compute):
            self.run_once("one",{"x":1})
            self.assertEqual(self.calls,2)
            self.run_once("two",{"x":1})
            self.assertEqual(self.calls,2)
    def test_evidence_namespace_snapshot_and_unbound_scope_recompute(self):
        with patch.dict(os.environ,ENV),patch.object(r,"compute",self.compute):
            self.run_once("one",{"x":1})
            self.run_once("two",{"x":1},dependency="two")
            self.run_once("three",{"x":1},namespace="different")
            self.run_once("four",{"x":2})
            self.run_once("five",{"x":1},grant=False)
            self.assertEqual(self.calls,10)
    def test_rotated_grant_never_reuses(self):
        with patch.object(r,"compute",self.compute):
            with patch.dict(os.environ,ENV):
                self.run_once("one",{"x":1})
            with patch.dict(os.environ,{TOKEN_HASH_ENV:"0"*64}):
                self.run_once("two",{"x":1})
            self.assertEqual(self.calls,4)
    def test_guard_rechecked_before_cached_result(self):
        with patch.dict(os.environ,ENV),patch.object(r,"compute",self.compute):
            self.run_once("one",{"x":1})
            def revoked():raise PermissionError("withdrawn")
            with self.assertRaises(PermissionError):self.run_once("two",{"x":1},guard=revoked)
            self.assertEqual(self.calls,2)
    def test_expiration_recomputes(self):
        with patch.dict(os.environ,ENV),patch.object(r,"compute",self.compute),patch.object(c.time,"monotonic",return_value=0):
            self.run_once("one",{"x":1})
            with patch.object(c.time,"monotonic",return_value=31):
                self.run_once("two",{"x":1})
            self.assertEqual(self.calls,4)
    def test_revocation_during_bound_run_invalidates_cache(self):
        from services.fabric.msc_context_manifest import ContextHold
        with patch.dict(os.environ,ENV),patch.object(r,"compute",self.compute):
            _,receipt=preflight_http(body(),{"Authorization":"Bearer "+TOKEN},environ=ENV)
            with bind_preflight(receipt),c.cache_scope(INPUT,context("one"),True):
                c.bind_dependencies({"revision":"one"},lambda:None,namespace="engine")
                c.verified_outcome({"x":1},r.compute)
                c.publish_verified({"x":1},r.compute,{"facts":{"x":1}})
                with patch.dict(os.environ,{TOKEN_HASH_ENV:"0"*64}):
                    with self.assertRaises(ContextHold):c.initial_outcome({"x":1},r.compute)
                with self.assertRaises(ContextHold):c.verified_outcome({"x":1},r.compute)
    def test_cache_hit_does_not_extend_initial_ttl(self):
        with patch.dict(os.environ,ENV),patch.object(r,"compute",self.compute),patch.object(c.time,"monotonic",return_value=0):
            self.run_once("one",{"x":1})
            with patch.object(c.time,"monotonic",return_value=29):
                self.run_once("two",{"x":1})
            with patch.object(c.time,"monotonic",return_value=31):
                self.run_once("three",{"x":1})
            self.assertEqual(self.calls,4)
