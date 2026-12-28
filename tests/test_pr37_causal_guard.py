import unittest
from services.fabric.msc_causal_guard import strip_claims,assess,causal_key,verify_cycle_causality

def logic(*rows):
    return {"trace":[{"rule_id":str(i),"round":1,"proposed":v} for i,v in enumerate(rows)]}

class CausalGuardTests(unittest.TestCase):
    def test_confounder_and_precedence_do_not_prove_cause(self):
        obs={"correlation":.99,"before":True,"confounder":"common load","verified_cause":"heat"}
        cleaned,r=strip_claims(obs)
        self.assertNotIn("verified_cause",cleaned)
        self.assertEqual(r["association_or_precedence_count"],3)
        receipt=assess(obs,logic(),{})
        self.assertTrue(receipt["review_hold"])
        self.assertEqual(receipt["verified_cause_count"],0)

    def test_nested_causal_claim_removed(self):
        cleaned,r=strip_claims({"signal":{"causal_effect":True,"correlation":.8}})
        self.assertEqual(cleaned,{"signal":{"correlation":.8}})
        self.assertEqual(r["held"][0]["path"],["signal","causal_effect"])

    def test_rule_and_world_claims_retained_without_promotion(self):
        r=assess({},logic({"root_cause":"x"}),{"relevant_entities":[{"entity_id":"e","state":{"cause":"y"}}]})
        self.assertEqual({x["lane"] for x in r["held_claims"]},{"rule_proposal","world_report"})
        self.assertFalse(r["intervention_dispatched"])

    def test_association_only_not_causal_claim(self):
        r=assess({"correlation":.9,"after":True},logic(),{})
        self.assertFalse(r["review_hold"])
        self.assertFalse(r["correlation_proves_causation"])
        self.assertFalse(causal_key("correlation"))

    def test_omissions_keep_hold(self):
        r=assess({},logic({"items":[{"cause":i} for i in range(300)]}),{})
        self.assertEqual(len(r["held_claims"]),256)
        self.assertEqual(r["omitted_claims"],44)
        self.assertTrue(r["review_hold"])

    def test_stale_receipt_detected(self):
        cycle={"observations":{},"logic":logic(),"world_context":{},"evidence":{"causal_guard":assess({},logic(),{})}}
        verify_cycle_causality(cycle)
        cycle["observations"]["cause"]="new"
        with self.assertRaisesRegex(ValueError,"stale"):
            verify_cycle_causality(cycle)
