import unittest
from services.fabric.msc_step_consistency import assess,filter_facts,verify_cycle_steps
from services.fabric.msc_claim_verification import digest

def fixture():
    a={"lane":"reported_observation","reference":"a","value_sha256":digest(True)}
    b={"lane":"earlier_hypothesis","reference":"c1","value_sha256":digest(True)}
    rows=[{"rule_id":"r1","round":1,"derived":{"x":True},"checks":[{"fact":"a","actual":True,"passed":True}]},
          {"rule_id":"r2","round":2,"derived":{"y":True},"checks":[{"fact":"x","actual":True,"passed":True}]}]
    claims=[{"claim_id":"c1","rule_id":"r1","round":1,"key":"x","value_sha256":digest(True),"applied_in_raw_logic":True,"status":"provenance_linked_hypothesis","premise_refs":[a]},
            {"claim_id":"c2","rule_id":"r2","round":2,"key":"y","value_sha256":digest(True),"applied_in_raw_logic":True,"status":"provenance_linked_hypothesis","premise_refs":[b]}]
    return {"facts":{"a":True,"x":True,"y":True},"trace":rows}, {"claims":claims,"unsupported_applied_keys":[]}

def run(logical,receipt,revision=True):
    receipt["logic_sha256"]=digest(logical)
    ledger={"claim_receipt_sha256":digest(receipt),"revision":"rev","assumptions":{"a":{"lane":"reported_observation","reference":"a","unknown":False,"revision":digest(revision)}}}
    return assess(logical,receipt,ledger),ledger

class StepConsistencyTests(unittest.TestCase):
    def test_valid_chain(self):
        l,r=fixture()
        self.assertFalse(run(l,r)[0]["review_hold"])

    def test_broken_assumption_cascades(self):
        l,r=fixture()
        out,_=run(l,r,False)
        self.assertEqual(out["invalidated_keys"],["x","y"])
        self.assertEqual(filter_facts(l["facts"],out),{"a":True})

    def test_same_round_dependency_rejected(self):
        l,r=fixture()
        l["trace"][1]["round"]=1
        r["claims"][1]["round"]=1
        self.assertEqual(run(l,r)[0]["invalidated_keys"],["y"])

    def test_untraced_applied_step_is_held(self):
        l,r=fixture()
        r["claims"].pop()
        self.assertEqual(run(l,r)[0]["invalidated_keys"],["y"])

    def test_typed_premise_mismatch(self):
        l,r=fixture()
        l["trace"][0]["checks"][0]["actual"]=1
        self.assertEqual(run(l,r)[0]["invalidated_keys"],["x","y"])

    def test_stale_receipt(self):
        l,r=fixture()
        out,ledger=run(l,r)
        cycle={"logic":l,"evidence":{"claim_verification":r,"assumption_ledger":ledger,"step_consistency":out}}
        verify_cycle_steps(cycle)
        l["facts"]["x"]=False
        with self.assertRaises(ValueError):
            verify_cycle_steps(cycle)
