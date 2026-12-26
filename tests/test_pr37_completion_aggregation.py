import unittest
from services.fabric.msc_completion_aggregation import aggregate

def fixture():
    graph={"declared":True,"graph_sha256":"g","order":["a","b","c"],"required_closure":["a","b"],
           "steps":[{"id":"a","goal_ref":"root","depends_on":[]},
                    {"id":"b","goal_ref":"child","depends_on":["a"]},
                    {"id":"c","goal_ref":"root","depends_on":[]}]}
    tree={"declared":True,"root":{"own_conditions_matched":True},
          "nodes":[{"id":"child","parent":"root","required":True,"own_conditions_matched":True}]}
    return graph,tree,{"explicit":True},{}
class CompletionTests(unittest.TestCase):
    def test_projection_is_not_verified_completion(self):
        r=aggregate(*fixture())
        self.assertFalse(r["parent_completion_verified"])
        self.assertEqual(r["unverified_mandatory_steps"],["a","b"])
        self.assertEqual(r["root"]["unverified_mandatory_children"],["child"])
    def test_partial_mandatory_model_never_parent_complete(self):
        r=aggregate(*fixture(),isolated_model=True,model_completed=["a"])
        self.assertTrue(r["model_partial_completion"])
        self.assertFalse(r["model_parent_complete"])
    def test_model_all_mandatory_only_optional_exception(self):
        r=aggregate(*fixture(),isolated_model=True,model_completed=["a","b"])
        self.assertTrue(r["model_parent_complete"])
        self.assertFalse(r["parent_completion_verified"])
        self.assertEqual(r["exceptions"],[{"step_id":"c","mandatory":False,"reason":"unverified","waives_requirement":False}])
    def test_native_completion_injection_denied(self):
        with self.assertRaises(PermissionError):aggregate(*fixture(),model_completed=["a"])
    def test_dependency_completion_required(self):
        with self.assertRaises(ValueError):aggregate(*fixture(),isolated_model=True,model_completed=["b"])
    def test_uncertainty_propagates(self):
        r=aggregate(*fixture(),uncertainties=["a"])
        self.assertEqual([x["reason"] for x in r["exceptions"]],["uncertain","dependency_held","unverified"])
    def test_exclusion_cannot_waive_required_step(self):
        g,t,n,b=fixture();b["excluded_steps"]=["b"]
        with self.assertRaises(ValueError):aggregate(g,t,n,b)
    def test_failed_child_condition_blocks_parent_even_model(self):
        g,t,n,b=fixture();t["nodes"][0]["own_conditions_matched"]=False
        self.assertFalse(aggregate(g,t,n,b,isolated_model=True,model_completed=["a","b"])["model_parent_complete"])
    def test_duplicate_disposition_denied(self):
        for kwargs in ({'uncertainties':['a','a']},{'isolated_model':True,'model_completed':['a','a']}):
            with self.assertRaises(ValueError):aggregate(*fixture(),**kwargs)
    def test_uncertainty_wins_over_exclusion(self):
        g,t,n,b=fixture();b.update(held_steps=['b'],excluded_steps=['b'])
        r=aggregate(g,t,n,b);self.assertIn('b',r['unverified_mandatory_steps'])
        self.assertEqual(next(x['reason'] for x in r['exceptions'] if x['step_id']=='b'),'uncertain')
    def test_parent_can_roll_up_mandatory_child_without_direct_step(self):
        g,t,n,b=fixture();g['steps'][0]['goal_ref']='child'
        self.assertTrue(aggregate(g,t,n,b,isolated_model=True,model_completed=['a','b'])['model_parent_complete'])
    def test_missing_hierarchy_parent_rejected(self):
        g,t,n,b=fixture();t["nodes"][0]["parent"]="missing"
        with self.assertRaises(ValueError):aggregate(g,t,n,b)

    def test_current_review_rollup_preserves_native_uncertainty(self):
        from unittest.mock import patch
        from services.fabric.msc_completion_aggregation import current_review
        g,t,n,b=fixture()
        c={"cycle_id":"c","evidence":{"plan_graph":g,"goal_decomposition":t,"normalized_goal":n,"plan_branches":b}}
        state={"cycle_id":"c","revision_sha256":"r","execution_allowed":False,"grants_authority":False,
            "verified_completed_steps":[],"uncertainties":[{"step_id":"a"}],"reconciliation_held_steps":["a","b"]}
        with patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",return_value={"revision_sha256":"r"}):
            result=current_review(c,state)
            self.assertEqual([x["reason"] for x in result["rollup"]["exceptions"]],["uncertain","dependency_held","unverified"])
            self.assertFalse(result["rollup"]["parent_completion_verified"])
            with self.assertRaises(ValueError):current_review(c,{**state,"revision_sha256":"other"})

    def test_current_rollup_includes_parallel_and_deadline_holds(self):
        from unittest.mock import patch
        from services.fabric.msc_completion_aggregation import current_review
        from services.fabric.msc_goal_normalization import digest
        g,t,n,b=fixture()
        c={"cycle_id":"c","evidence":{"plan_graph":g,"goal_decomposition":t,"normalized_goal":n,"plan_branches":b}}
        base={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,"grants_authority":False}
        isolation={**base,"native_probe_held_steps":[]}
        isolation["native_isolation_sha256"]=digest(isolation)
        parallel={**base,"isolation_sha256":isolation["native_isolation_sha256"],"held_steps":["c"],"parallel_dispatch_allowed":False}
        parallel["native_parallel_sha256"]=digest(parallel)
        deadline={**base,"native_parallel_sha256":parallel["native_parallel_sha256"],"completion_guaranteed":False,
            "rows":[{"step_id":"a","status":"deadline_elapsed"}],"miss_risk_steps":["a"]}
        deadline["live_deadline_sha256"]=digest(deadline)
        with patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",return_value={"revision_sha256":"r"}):
            r=current_review(c,None,isolation,parallel=parallel,deadline=deadline)
            self.assertEqual(r["live_review_blockers"],[{"step_id":"a","reasons":["deadline_review_risk"]},{"step_id":"c","reasons":["parallel_review_hold"]}])
            self.assertEqual([x["reason"] for x in r["rollup"]["exceptions"]],["uncertain","dependency_held","uncertain"])
            self.assertFalse(r["rollup"]["parent_completion_verified"])
            changed={**deadline,"miss_risk_steps":[]}
            changed["live_deadline_sha256"]=digest({k:v for k,v in changed.items() if k!="live_deadline_sha256"})
            with self.assertRaises(ValueError):current_review(c,None,isolation,parallel=parallel,deadline=changed)
