import unittest
from services.fabric.msc_counterexample_search import search,disposition,digest

def rule(i,value,expected=True):
    return {"rule_id":str(i),"enabled":True,"when":[{"fact":"a","op":"eq","value":expected}],"then":{"x":value}}

def run(rules,facts):
    return search(rules,facts,lambda a,o,b:a==b)

class CounterexampleTests(unittest.TestCase):
    def test_applicable_opposing_rule_retained(self):
        rules=[rule(1,True),rule(2,False)]
        facts={"a":True,"x":True}
        r=run(rules,facts)
        self.assertTrue(r["opposition_found"])
        self.assertEqual([x["rule_id"] for x in r["opposing_rules"]],["2"])
        self.assertFalse(r["external_lookup_dispatched"])
        self.assertIs(r["opposing_rules"][0]["opposing_value"],False)

    def test_missing_and_wrong_typed_premises_not_applicable(self):
        self.assertFalse(run([rule(1,False)],{"x":True})["opposition_found"])
        self.assertFalse(run([rule(1,False)],{"a":1,"x":True})["opposition_found"])

    def test_opposition_cap_preserves_hold(self):
        r=run([rule(i,False) for i in range(150)],{"a":True,"x":True})
        self.assertEqual(len(r["opposing_rules"]),128)
        self.assertEqual(r["omitted_opposing_rules"],22)
        self.assertFalse(r["scan_complete"])
        self.assertTrue(r["opposition_found"])

    def test_disabled_rule_excluded(self):
        r=rule(1,False)
        r["enabled"]=False
        self.assertFalse(run([r],{"a":True,"x":True})["opposition_found"])

    def test_digest_mismatch_blocks_review(self):
        rules=[rule(1,True)]
        facts={"a":True,"x":True}
        r=run(rules,facts)
        logical={"facts":facts,"rule_set_projection":{"sha256":digest(rules)}}
        self.assertFalse(disposition(r,{"disagreements":[]},logical)["review_hold"])
        logical["facts"]={"a":True,"x":False}
        self.assertTrue(disposition(r,{"disagreements":[]},logical)["review_hold"])

    def test_existing_graph_conflict_blocks_even_without_opposing_rule(self):
        r=run([],{"x":True})
        logical={"facts":{"x":True},"rule_set_projection":{"sha256":digest([])}}
        graph={"disagreements":[{"address":["cycle","x"],"candidates":[{"claim_id":"a"},{"claim_id":"b"}]}]}
        receipt=disposition(r,graph,logical)
        self.assertTrue(receipt["review_hold"])
        self.assertEqual(receipt["retained_conflicts"][0]["claim_ids"],["a","b"])
        self.assertFalse(receipt["absence_proves_truth"])
