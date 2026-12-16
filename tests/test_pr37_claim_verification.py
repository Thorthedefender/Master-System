import copy
import unittest
from services.fabric.msc_claim_verification import digest,verify_claims,candidate_facts

def fixture():
    observations={"reported":True}
    runtime={"confidence":.2}
    projection={"complete":True,"sha256":"a"*64,"count":2}
    manifest={"run_id":"run","items":[
        {"lane":"observation","reference":"reported","origin":"caller_report","observed_projection_sha256":digest(True)},
        {"lane":"logic_evaluation","reference":"eval","observed_projection_sha256":digest(projection)}]}
    logical={"evaluation_id":"eval","rule_set_projection":projection,
        "facts":{**observations,**runtime,"first":True,"second":True},
        "contradiction_guard":{"all_rule_derivations_held":False},
        "trace":[
            {"rule_id":"r1","round":1,"checks":[{"fact":"reported","op":"eq","value":True,"actual":True,"passed":True}],
             "proposed":{"first":True},"derived":{"first":True},"held":{}},
            {"rule_id":"r2","round":2,"checks":[{"fact":"first","op":"eq","value":True,"actual":True,"passed":True}],
             "proposed":{"second":True},"derived":{"second":True},"held":{}}]}
    return dict(manifest=manifest,observations=observations,runtime_facts=runtime,seed={**observations,**runtime},logical=logical,graph={"disagreements":[]})

class ClaimVerificationTests(unittest.TestCase):
    def test_exact_premises_and_earlier_hypothesis(self):
        x=fixture()
        r=verify_claims(**x)
        self.assertEqual(r["unsupported_applied_keys"],[])
        self.assertEqual(r["claims"][0]["premise_refs"][0]["lane"],"reported_observation")
        self.assertEqual(r["claims"][1]["premise_refs"][0]["reference"],r["claims"][0]["claim_id"])
        self.assertEqual(r["externally_verified_claim_count"],0)
        self.assertTrue(all(not c["externally_verified"] for c in r["claims"]))

    def test_fabricated_citation_missing_manifest_and_transitive_hold(self):
        x=fixture()
        x["manifest"]["items"].pop(0)
        x["logical"]["trace"][0]["checks"][0]["citation"]="https://fabricated.invalid/source"
        r=verify_claims(**x)
        self.assertEqual(r["unsupported_applied_keys"],["first","second"])
        self.assertEqual(r["claims"][0]["status"],"unverified_hypothesis")
        self.assertNotIn("first",candidate_facts(x["logical"],r))
        self.assertNotIn("second",candidate_facts(x["logical"],r))

    def test_absent_negative_premise_not_evidence(self):
        x=fixture()
        x["logical"]["trace"][0]["checks"]=[{"fact":"absent","op":"exists","value":False,"actual":None,"passed":True}]
        self.assertEqual(verify_claims(**x)["unsupported_applied_keys"],["first","second"])

    def test_wrong_typed_actual_and_same_round_are_held(self):
        x=fixture()
        x["logical"]["trace"][0]["checks"][0]["actual"]=1
        self.assertEqual(verify_claims(**x)["unsupported_applied_keys"],["first","second"])
        x=fixture()
        x["logical"]["trace"][1]["round"]=1
        self.assertEqual(verify_claims(**x)["unsupported_applied_keys"],["second"])

    def test_conflict_and_rule_projection_drift_hold(self):
        x=fixture()
        x["graph"]["disagreements"]=[{"address":["cycle","reported"]}]
        self.assertEqual(verify_claims(**x)["unsupported_applied_keys"],["first","second"])
        x=fixture()
        x["logical"]["rule_set_projection"]["sha256"]="b"*64
        self.assertFalse(verify_claims(**x)["rule_projection_bound"])

    def test_untraced_output_and_receipt_replay_tampering(self):
        x=fixture()
        x["logical"]["facts"]["invented"]="fact"
        r=verify_claims(**x)
        self.assertEqual(r["unsupported_applied_keys"],["invented"])
        altered=copy.deepcopy(x["logical"])
        altered["facts"]["first"]=False
        with self.assertRaisesRegex(ValueError,"receipt_mismatch"):
            candidate_facts(altered,r)

    def test_shared_output_with_unlinked_coderivation_blocks_descendant(self):
        x=fixture()
        extra=copy.deepcopy(x["logical"]["trace"][0])
        extra["rule_id"]="r3"
        extra["checks"]=[{"fact":"absent","op":"exists","value":False,"actual":None,"passed":True}]
        x["logical"]["trace"].insert(1,extra)
        self.assertEqual(verify_claims(**x)["unsupported_applied_keys"],["first","second"])
