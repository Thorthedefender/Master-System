import unittest
from test_pr37_alternative_hypotheses import claim,fixture
from services.fabric.msc_alternative_hypotheses import compare

class AlternativeReceiptTests(unittest.TestCase):
    def test_unbound_or_omitted_opposition_keeps_hold(self):
        for counter in ({"rule_search_bound":False},{"rule_search_bound":True,"omitted_opposing_rules":1},
                        {"rule_search_bound":True,"review_hold":None}):
            x=fixture([claim(1,True)])
            x["counterexamples"].update(counter)
            r=compare(**x)
            self.assertTrue(r["review_hold"])
            self.assertFalse(r["comparison_complete_for_input"])

    def test_claim_reference_is_detached(self):
        x=fixture([claim(1,True)])
        r=compare(**x)
        x["claims"]["claims"][0]["premise_refs"][0]["reference"]="changed"
        self.assertEqual(r["groups"][0]["alternatives"][0]["premise_refs"][0]["reference"],"a")

    def test_valid_bound_receipt_no_automatic_winner(self):
        x=fixture([claim(1,True)])
        x["counterexamples"]["rule_search_bound"]=True
        r=compare(**x)
        self.assertTrue(r["comparison_complete_for_input"])
        self.assertIsNone(r["groups"][0]["selected_candidate"])
        self.assertFalse(r["grants_authority"])
