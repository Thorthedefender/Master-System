import unittest
from test_pr37_replay_cache import INPUT,context
from services.fabric.msc_replay_cache import cache_scope,bind_dependencies,verified_outcome

class ReplayScopeDenials(unittest.TestCase):
    def test_invalid_run_identity_cannot_bind_scope(self):
        for inputs,runtime in ((INPUT,context(" ")),([],context()),(INPUT,context("x"*257))):
            with self.assertRaisesRegex(ValueError,"invalid_replay_cache_scope"):
                with cache_scope(inputs,runtime,False):
                    self.fail("invalid scope admitted")

    def test_denied_namespace_change_preserves_original_guard(self):
        calls=[]
        def prior():
            calls.append("prior")
        def replacement():
            calls.append("replacement")
        with cache_scope(INPUT,context(),False):
            bind_dependencies({"version":1},prior,namespace="fixture")
            with self.assertRaisesRegex(ValueError,"replay_namespace_replacement_denied"):
                bind_dependencies({"version":1},replacement,namespace="other")
            verified_outcome({"x":1},lambda x:{"facts":x})
        self.assertTrue(calls)
        self.assertTrue(all(call=="prior" for call in calls))
