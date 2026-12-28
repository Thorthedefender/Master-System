import unittest
from unittest.mock import patch
from services.fabric.msc_selective_replanning import assess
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
    def test_changed_mandatory_membership_propagates(self):
        old=graph();new=graph();old['required_closure']=['a','b'];new['required_closure']=['a','b','c']
        self.assertEqual(compare(old,new,global_change=False)['changed_steps'],['c'])
    def test_foreign_checkpoint_and_missing_hold_denied(self):
        a={'declared':True,'scope_admitted':True,'cycle_id':'old','revision_sha256':'r','scope_sha256':'s','objective_sha256':'o'}
        b={**a,'cycle_id':'new','revision_sha256':'n'}
        c={'evidence':{'plan_graph':graph(),'source_dependencies':{'dependencies':[],'world_revision':1,'rule_revision':'r'}},'observations':{},'constraints':[]}
        state={'cycle_id':'other','revision_sha256':'r','execution_allowed':False,'grants_authority':False,'automatic_retry_allowed':False,'verified_completed_steps':[],'uncertainties':[{'step_id':'a'}],'reconciliation_held_steps':[]}
        for s in (state,{**state,'cycle_id':'old'}):
            with patch('services.fabric.msc_selective_replanning.verify_cycle_plan_revision',side_effect=[a,b]):
                with self.assertRaises(ValueError):assess(c,c,s)
    def test_unknown_checkpoint_denied(self):
        with self.assertRaises(ValueError):compare(graph(),graph(),global_change=False,protected=["x"])

    def test_domain_revision_change_invalidates_all_retained_steps(self):
        from copy import deepcopy
        a={"declared":True,"scope_admitted":True,"cycle_id":"old","revision_sha256":"r","scope_sha256":"s","objective_sha256":"o"}
        b={**a,"cycle_id":"new","revision_sha256":"n"}
        c={"evidence":{"plan_graph":graph(),"source_dependencies":{"dependencies":[],"world_revision":1,"rule_revision":"r"},
            "domain_adapter":{"typed":True,"native_evidence":{"source_revision_sha256":"old"}}},"observations":{},"constraints":[]}
        fresh=deepcopy(c);fresh["evidence"]["domain_adapter"]["native_evidence"]["source_revision_sha256"]="new"
        with patch("services.fabric.msc_selective_replanning.verify_cycle_plan_revision",side_effect=[a,b]):
            result=assess(c,fresh)
        self.assertTrue(result["global_input_or_source_change"])
        self.assertEqual(result["affected_steps"],["a","b","c"])

    def test_checkpoint_hold_inventory_must_include_every_descendant(self):
        a={"declared":True,"scope_admitted":True,"cycle_id":"old","revision_sha256":"r","scope_sha256":"s","objective_sha256":"o"}
        b={**a,"cycle_id":"new","revision_sha256":"n"}
        c={"evidence":{"plan_graph":graph(),"source_dependencies":{"dependencies":[],"world_revision":1,"rule_revision":"r"}},"observations":{},"constraints":[]}
        state={"cycle_id":"old","revision_sha256":"r","execution_allowed":False,"grants_authority":False,
            "automatic_retry_allowed":False,"verified_completed_steps":[],"uncertainties":[{"step_id":"a"}],"reconciliation_held_steps":["a"]}
        with patch("services.fabric.msc_selective_replanning.verify_cycle_plan_revision",side_effect=[a,b]):
            with self.assertRaises(ValueError):assess(c,c,state)
        with patch("services.fabric.msc_selective_replanning.verify_cycle_plan_revision",side_effect=[a,b]):
            self.assertTrue(assess(c,c,{**state,"reconciliation_held_steps":["a","b"]})["review_hold"])

    def test_replan_rejects_duplicate_protected_and_nonboolean_change(self):
        with self.assertRaises(ValueError):compare(graph(),graph(),global_change=False,protected=["a","a"])
        with self.assertRaises(ValueError):compare(graph(),graph(),global_change=1)
