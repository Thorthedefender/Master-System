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

    def test_native_probe_hold_propagates_only_to_dependent_branch(self):
        from unittest.mock import patch
        from services.fabric.msc_branch_failure_isolation import live_review
        from services.fabric.msc_goal_normalization import digest
        g=graph();g["declared"]=True
        c={"cycle_id":"c","evidence":{"plan_graph":g}}
        review={"receipt_sha256":"review","cycle_id":"c","revision_sha256":"r","operator_review_attested":True,"execution_approval":False,"grants_authority":False}
        def report(field,flag,pin):
            r={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,"grants_authority":False,
                field:[{"step_id":k,flag:k!="b","blockers":["probe_failed"] if k=="b" else []} for k in g["order"]]}
            r[pin]=digest(r);return r
        with patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",return_value={"revision_sha256":"r"}):
            result=live_review(c,review,report("step_checks","native_read_preflight_passed","live_feasibility_sha256"),
                report("steps","native_footprint_available","live_impact_sha256"),[])
        self.assertEqual(result["isolation"]["optional_held_steps"],["b","d"])
        self.assertEqual(result["isolation"]["mandatory_held_steps"],[])
        self.assertEqual(result["direct_hold_reasons"],[{"step_id":"b","blockers":["native_footprint_available_held","native_read_preflight_passed_held","probe_failed"]}])
        self.assertFalse(result["execution_allowed"])

    def test_live_probe_rejects_resealed_authority_and_invalid_row(self):
        from unittest.mock import patch
        from services.fabric.msc_branch_failure_isolation import live_review
        from services.fabric.msc_goal_normalization import digest
        g=graph();g["declared"]=True
        c={"cycle_id":"c","evidence":{"plan_graph":g}}
        review={"receipt_sha256":"review","cycle_id":"c","revision_sha256":"r","operator_review_attested":True,"execution_approval":False,"grants_authority":False}
        def report(field,flag,pin):
            r={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,"grants_authority":False,
                field:[{"step_id":k,flag:True,"blockers":[]} for k in g["order"]]}
            r[pin]=digest(r);return r
        a=report("step_checks","native_read_preflight_passed","live_feasibility_sha256")
        b=report("steps","native_footprint_available","live_impact_sha256")
        with patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",return_value={"revision_sha256":"r"}):
            for changed in ({**a,"grants_authority":True},{**a,"step_checks":[{**a["step_checks"][0],"native_read_preflight_passed":1},*a["step_checks"][1:]]}):
                changed["live_feasibility_sha256"]=digest({k:v for k,v in changed.items() if k!="live_feasibility_sha256"})
                with self.assertRaises(ValueError):live_review(c,review,changed,b,[])
            with self.assertRaises(PermissionError):live_review(c,{**review,"cycle_id":"other"},a,b,[])
