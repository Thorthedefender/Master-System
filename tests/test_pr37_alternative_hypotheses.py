import unittest
from services.fabric.msc_alternative_hypotheses import compare,digest,verify_cycle_alternatives

def claim(i,value):
    return {"claim_id":str(i),"rule_id":"rule"+str(i),"key":"x","value_sha256":digest(value),
            "premise_refs":[{"lane":"reported_observation","reference":"a","value_sha256":digest(True)}],
            "status":"provenance_linked_hypothesis"}

def fixture(claims):
    return dict(manifest={"run_id":"r"},constraints=["keep safe"],claims={"claims":claims},
                graph={"disagreements":[]},counterexamples={"opposing_rules":[],"review_hold":False,"omitted_opposing_rules":0})

class AlternativesTests(unittest.TestCase):
    def test_distinct_values_share_context_but_no_winner(self):
        r=compare(**fixture([claim(1,True),claim(2,False)]))
        self.assertEqual(r["groups"][0]["distinct_value_count"],2)
        self.assertIsNone(r["groups"][0]["selected_candidate"])
        self.assertTrue(r["review_hold"])

    def test_same_value_distinct_rule_paths(self):
        r=compare(**fixture([claim(1,True),claim(2,True)]))
        self.assertEqual(r["groups"][0]["status"],"multiple_paths")
        self.assertEqual(len(r["groups"][0]["alternatives"]),2)
        self.assertFalse(r["probabilities_assigned"])

    def test_duplicate_exact_path_not_counted_twice(self):
        r=compare(**fixture([claim(1,True),claim(1,True)]))
        self.assertEqual(r["retained_count"],1)

    def test_opposing_rule_preserved(self):
        x=fixture([claim(1,True)])
        x["counterexamples"]["opposing_rules"]=[{"key":"x","rule_id":"r2","opposing_value_sha256":digest(False),"premises":[],"status":"candidate"}]
        self.assertTrue(compare(**x)["review_hold"])

    def test_truncation_fails_closed(self):
        r=compare(**fixture([claim(i,True) for i in range(300)]))
        self.assertGreater(r["omitted_count"],0)
        self.assertTrue(r["review_hold"])

    def test_constraint_change_invalidates_receipt(self):
        x=fixture([claim(1,True)])
        cycle={"context_manifest":x["manifest"],"constraints":x["constraints"],"contradiction_graph":x["graph"],
               "evidence":{"claim_verification":x["claims"],"counterexample_search":x["counterexamples"],"alternative_hypotheses":compare(**x)}}
        verify_cycle_alternatives(cycle)
        cycle["constraints"]=["changed"]
        with self.assertRaisesRegex(ValueError,"stale"):
            verify_cycle_alternatives(cycle)
