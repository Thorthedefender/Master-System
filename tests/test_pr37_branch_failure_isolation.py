import unittest
from services.fabric.msc_branch_failure_isolation import classify,from_recovery

def graph():
    return {"graph_sha256":"g","order":["a","b","c","d","e"],"required_closure":["a","c"],
        "steps":[{"id":"a","depends_on":[]},{"id":"b","depends_on":[]},
            {"id":"c","depends_on":["a"]},{"id":"d","depends_on":["b"]},{"id":"e","depends_on":[]}]}
class IsolationTests(unittest.TestCase):
    def test_optional_failure_does_not_cancel_independent_required(self):
        r=classify(graph(),{"a":"verified_completed","b":"failed","c":"verified_completed","e":"verified_completed"},isolated_model=True)
        self.assertEqual(r["disposition"],"model_partial_completion")
        self.assertEqual(r["optional_held_steps"],["b","d"])
        self.assertEqual(r["mandatory_held_steps"],[])
        self.assertFalse(r["native_partial_completion_verified"])
    def test_required_failure_propagates(self):
        r=classify(graph(),{"a":"failed"})
        self.assertEqual(r["mandatory_held_steps"],["a","c"])
        self.assertEqual(r["disposition"],"mandatory_held")
        self.assertIn("e",r["independent_review_ready_steps"])
    def test_uncertainty_propagates_only_to_dependents(self):
        r=classify(graph(),{"b":"uncertain"})
        self.assertEqual(r["optional_held_steps"],["b","d"])
        self.assertEqual(r["independent_review_ready_steps"],["a","e"])
        self.assertFalse(r["automatic_retry_allowed"])
    def test_no_native_completion_invention(self):
        with self.assertRaises(PermissionError):classify(graph(),{"a":"verified_completed"})
    def test_truthy_nonboolean_model_cannot_admit_completion(self):
        for flag in (1,'true',[],None):
            with self.assertRaises(ValueError):classify(graph(),{'a':'verified_completed'},isolated_model=flag)
    def test_overlapping_native_conditional_projection_preserves_uncertainty(self):
        c={'evidence':{'plan_graph':graph(),'plan_branches':{'excluded_steps':['b'],'held_steps':['b']}}}
        r=from_recovery(c,[])
        self.assertEqual(r['optional_held_steps'],['b','d'])
        self.assertEqual(next(v for v in r['steps'] if v['step_id']=='b')['state'],'uncertain')
    def test_completion_requires_prerequisites(self):
        with self.assertRaises(ValueError):classify(graph(),{"c":"verified_completed"},isolated_model=True)
    def test_cannot_exclude_required(self):
        with self.assertRaises(ValueError):classify(graph(),{"a":"excluded"})
    def test_unknown_step_rejected(self):
        with self.assertRaises(ValueError):classify(graph(),{"x":"failed"})
    def test_recovery_conditional_holds(self):
        c={"evidence":{"plan_graph":graph(),"plan_branches":{"excluded_steps":["b"],"held_steps":[]}}}
        r=from_recovery(c,[])
        self.assertEqual(r["optional_held_steps"],["d"])
        self.assertFalse(r["execution_allowed"])
    def test_all_completed_model_only(self):
        r=classify(graph(),{k:"verified_completed" for k in graph()["order"]},isolated_model=True)
        self.assertEqual(r["disposition"],"model_complete")
        self.assertFalse(r["native_completion_verified"])
