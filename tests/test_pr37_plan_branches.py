import unittest
from services.fabric.msc_plan_branches import assess_graph,alternative_reasons,SCHEMA

def fixture():
    graph={"declared":True,"graph_sha256":"graph","required_closure":["a"],"order":["a","b","c","d"],
        "steps":[{"id":"a","depends_on":[]},{"id":"b","depends_on":["a"]},
                 {"id":"c","depends_on":["a"]},{"id":"d","depends_on":["b"]}]}
    o={"plan_branches":{"schema":SCHEMA,"branches":[{"id":"choose","predicate":{"fact":"ready","op":"eq","value":True},
        "true_steps":["b"],"false_steps":["c"]}]}}
    return graph,o
def run(facts,scoped=True):
    g,o=fixture();return assess_graph(g,o,facts,scoped)
class BranchTests(unittest.TestCase):
    def test_true_selects_only_true_branch(self):
        r=run({"ready":True})
        self.assertEqual(r["selected_review_steps"],["b"])
        self.assertEqual(r["excluded_steps"],["c"])
        self.assertEqual(alternative_reasons(r,["a","b"]),[])
        self.assertIn("unselected_conditional_branch",alternative_reasons(r,["a","b","c"]))
    def test_false_propagates_exclusion(self):
        r=run({"ready":False})
        self.assertEqual(r["selected_review_steps"],["c"])
        self.assertEqual(r["excluded_steps"],["b","d"])
    def test_missing_or_wrong_type_never_false(self):
        for f in ({},{"ready":None},{"ready":1},{"ready":"false"}):
            r=run(f)
            self.assertEqual(r["branches"][0]["truth"],"unknown")
            self.assertEqual(r["held_steps"],["b","c","d"])
            self.assertTrue(r["review_hold"])
    def test_unadmitted_scope_unknown(self):
        self.assertTrue(run({"ready":True},False)["review_hold"])
    def test_mandatory_and_duplicate_membership_rejected(self):
        for ids in (["a"],["c"],["b","b"]):
            g,o=fixture();o["plan_branches"]["branches"][0]["true_steps"]=ids
            with self.assertRaises(ValueError):assess_graph(g,o,{"ready":True},True)
    def test_reserved_control_predicate_rejected(self):
        g,o=fixture();o["plan_branches"]["branches"][0]["predicate"]["fact"]="plan_branches"
        with self.assertRaises(ValueError):assess_graph(g,o,{},True)
    def test_selected_branch_with_excluded_prerequisite_held(self):
        g,o=fixture();g["steps"][2]["depends_on"]=["b"]
        r=assess_graph(g,o,{"ready":False},True)
        self.assertEqual(r["conflicting_selected_steps"],["c"])
        self.assertTrue(r["review_hold"])
    def test_no_branch_authority(self):
        r=run({"ready":True})
        self.assertFalse(r["execution_allowed"])
        self.assertFalse(r["external_truth_verified"])
