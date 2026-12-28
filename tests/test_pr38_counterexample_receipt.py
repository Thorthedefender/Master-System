import unittest
from test_pr37_counterexample_search import rule,run,digest
from services.fabric.msc_counterexample_search import disposition

class CounterexampleReceiptTests(unittest.TestCase):
    def test_inconsistent_receipt_remains_held(self):
        rules=[rule(1,False)]
        facts={"a":True,"x":True}
        r=run(rules,facts)
        logical={"facts":facts,"rule_set_projection":{"sha256":digest(rules)}}
        self.assertTrue(disposition({**r,"opposition_found":False},{"disagreements":[]},logical)["review_hold"])
        self.assertTrue(disposition({**r,"external_lookup_dispatched":True},{"disagreements":[]},logical)["review_hold"])

    def test_malformed_empty_metadata_still_held(self):
        facts={"x":True}
        r=run([],facts)
        logical={"facts":facts,"rule_set_projection":{"sha256":digest([])}}
        for changed in ({**r,"opposing_rules":{}},{**r,"omitted_opposing_rules":False},
                        {**r,"grants_authority":True}):
            self.assertTrue(disposition(changed,{"disagreements":[]},logical)["review_hold"])

    def test_retained_opposition_is_detached(self):
        rules=[rule(1,{"value":False})]
        facts={"a":True,"x":{"value":True}}
        r=run(rules,facts)
        rules[0]["then"]["x"]["value"]=True
        self.assertEqual(r["opposing_rules"][0]["opposing_value"],{"value":False})
