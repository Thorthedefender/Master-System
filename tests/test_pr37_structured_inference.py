import copy
import unittest
from services.fabric.msc_structured_inference import build,verify_cycle_inference,deserialize,digest
from services.fabric.msc_evidence_envelope import evidence_envelope
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_abstention import native_disposition
from services.fabric.msc_missing_information import information_steps,missing_information

def fixture():
    obs={"a":True}
    logic={"trace":[{"rule_id":"r","round":1,"proposed":{"x":True},"derived":{"x":True},"held":{}}]}
    ev=evidence_envelope(obs,{},logic)
    receipt={"logic_sha256":digest(logic),"grants_authority":False,"unsupported_applied_keys":[],
             "claims":[{"claim_id":"a"*64,"rule_id":"r","round":1,"key":"x","value_sha256":digest(True),
                        "status":"provenance_linked_hypothesis","externally_verified":False,"applied_in_raw_logic":True,"premise_refs":[]}]}
    ev["claim_verification"]=receipt
    ev["step_consistency"]={"invalidated_keys":[],"review_hold":False}
    ev["numerical_verification"]={"invalidated_target_keys":[],"review_hold":False}
    for k in ("constraint_verification","temporal_verification","counterexample_search","alternative_hypotheses","causal_guard","context_authority_boundary","reasoning_termination","domain_adapter","intent_boundary","multi_goal_context","normalized_goal","goal_decomposition","plan_graph","plan_alternatives"):
        ev[k]={"review_hold":False}
    uncertainty={"planning_score_ceiling":.35,"statistical_probability":False,"grants_authority":False,"status":"insufficient_verified_evidence","reasons":[]}
    graph={"count":0}
    ev["missing_information"]=missing_information(manifest={"run_id":"run","gaps":[]},observations=obs,
        claim_receipt=receipt,identity={"held_claim_count":0},relationship={"held_claim_count":0})
    ev["abstention"]=native_disposition(ev["missing_information"],uncertainty,graph,receipt)
    return {"cycle_id":"cycle","runtime_context":{"run_id":"run"},"observations":obs,"constraints":[],
            "logic":logic,"evidence":ev,"confidence":.35,"uncertainty":uncertainty,"contradiction_graph":graph,
            "candidate_plan":["Review candidate."],"action":{"status":"candidate_only","requires_human_approval":True,"may_execute":False,"external_execution_performed":False}}

class StructuredInferenceTests(unittest.TestCase):
    def test_lanes_separate_and_no_verified_external_fact(self):
        result=build(fixture())
        self.assertEqual(result["reported_observations"][0]["key"],"a")
        self.assertEqual(result["hypotheses"][0]["key"],"x")
        self.assertEqual(result["verified_external_facts"],[])
        self.assertFalse(result["next_actions"][0]["execution_allowed"])

    def test_malformed_claim_rejected(self):
        c=fixture()
        c["evidence"]["claim_verification"]["claims"][0]["round"]="1"
        with self.assertRaises(ValueError):
            build(c)

    def test_value_mismatch_and_missing_claim_rejected(self):
        for mutation in ("digest","missing"):
            c=fixture()
            if mutation=="digest":
                c["evidence"]["claim_verification"]["claims"][0]["value_sha256"]="b"*64
            else:
                c["evidence"]["claim_verification"]["claims"].clear()
            with self.assertRaises(ValueError):
                build(c)

    def test_self_approval_rejected(self):
        c=fixture()
        c["action"]["may_execute"]=True
        with self.assertRaises(ValueError):
            build(c)

    def test_hold_requires_conditional_plan(self):
        c=fixture()
        c["evidence"]["temporal_verification"]["review_hold"]=True
        with self.assertRaises(ValueError):
            build(c)
        ev=c["evidence"]
        ev["missing_information"]=missing_information(manifest={"run_id":"run","gaps":["temporal_review_required"]},
            observations=c["observations"],claim_receipt=ev["claim_verification"],
            identity={"held_claim_count":0},relationship={"held_claim_count":0})
        ev["abstention"]=native_disposition(ev["missing_information"],c["uncertainty"],c["contradiction_graph"],ev["claim_verification"])
        c["candidate_plan"]=information_steps(ev["missing_information"])
        self.assertTrue(build(c)["review_hold"])

    def test_stale_output_rejected(self):
        c=fixture()
        c["evidence"]["structured_inference"]=build(c)
        verify_cycle_inference(c)
        c["evidence"]["structured_inference"]["next_actions"][0]["text"]="Execute now."
        with self.assertRaises(ValueError):
            verify_cycle_inference(c)

    def test_noncanonical_and_duplicate_json_rejected(self):
        with self.assertRaises(ValueError):
            deserialize(b'{"schema":"MSC-STRUCTURED-INFERENCE-1.0","schema":"other"}')

    def test_deserializer_rejects_execution_permission(self):
        output=build(fixture())
        output["next_actions"][0]["execution_allowed"]=True
        with self.assertRaises(ValueError):
            deserialize(canonical(output))
