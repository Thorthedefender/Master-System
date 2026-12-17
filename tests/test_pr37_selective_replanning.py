import unittest
from services.fabric.msc_selective_replanning import compare

def graph(deps=None):
    return {"order":["a","b","c"],"steps":[{"id":"a","depends_on":[]},
        {"id":"b","depends_on":deps if deps is not None else ["a"]},{"id":"c","depends_on":[]}]}
class ReplanningTests(unittest.TestCase):
    def test_local_dependency_change_preserves_independent_steps(self):
        r=compare(graph(),graph([]),global_change=False)
        self.assertEqual(r["changed_steps"],["b"])
        self.assertEqual(r["unaffected_retained_steps"],["a","c"])
    def test_downstream_change_propagates(self):
        old=graph();new=graph();new["steps"][0]["capability_revision"]=2
        self.assertEqual(compare(old,new,global_change=False)["affected_steps"],["a","b"])
    def test_global_change_conservatively_affects_all(self):
        r=compare(graph(),graph(),global_change=True)
        self.assertEqual(r["affected_steps"],["a","b","c"])
    def test_uncertainty_cannot_be_carried_as_completed(self):
        r=compare(graph(),graph([]),global_change=False,protected=["b"])
        self.assertTrue(r["review_hold"])
        self.assertFalse(r["native_completed_effects_verified"])
        self.assertFalse(r["automatic_retry_allowed"])
    def test_even_unaffected_uncertain_step_blocks_reuse(self):
        self.assertTrue(compare(graph(),graph([]),global_change=False,protected=["c"])["review_hold"])
    def test_removed_protected_step_held(self):
        new=graph();new["steps"].pop();new["order"].pop()
        r=compare(graph(),new,global_change=False,protected=["c"])
        self.assertEqual(r["protected_affected_steps"],["c"])
    def test_unknown_checkpoint_denied(self):
        with self.assertRaises(ValueError):compare(graph(),graph(),global_change=False,protected=["x"])
