import copy
import unittest
from services.fabric.msc_independent_self_check import assess,verify_cycle_self_check,HOLDS
from services.fabric.msc_reasoning_uncertainty import initial_support,propagate
from services.fabric.msc_missing_information import missing_information,information_steps
from services.fabric.msc_abstention import native_disposition
from services.fabric.msc_identity_grounding import split_identity_claims
from services.fabric.msc_relationship_grounding import split_relationship_claims

def fixture():
    obs={"x":1}
    clean,identity=split_identity_claims(obs)
    _,relationship=split_relationship_claims(clean)
    manifest={"gaps":[],"run_id":"run"}
    ev={k:{"review_hold":False} for k in HOLDS}
    ev["claim_verification"]={"unsupported_applied_keys":[]}
    ev["numerical_verification"]["review_hold"]=True
    info=missing_information(manifest={**manifest,"gaps":["numerical_review_required"]},
        observations=obs,claim_receipt=ev["claim_verification"],identity=identity,relationship=relationship)
    mem={"items":[]}; assoc={"associations":[]}; graph={"count":0}
    u=propagate(initial_support(mem,assoc,0),gaps=["missing_information_checklist"],conflict_count=0,derivations_held=False)
    ev.update(missing_information=info,abstention=native_disposition(info,u,graph,ev["claim_verification"]))
    c={"goal":"review","observations":obs,"constraints":[],"context_manifest":manifest,"evidence":ev,
        "identity_grounding":identity,"relationship_grounding":relationship,"memory_recall":mem,"associative_reasoning":assoc,
        "world_context":{"summary":{}},"contradiction_graph":graph,"logic":{"contradiction_guard":{"all_rule_derivations_held":False}},
        "uncertainty":u,"confidence":u["planning_score_ceiling"],"candidate_plan":information_steps(info),
        "action":{"status":"candidate_only","requires_human_approval":True,"may_execute":False,"external_execution_performed":False}}
    ev["independent_self_check"]=assess(c)
    return c

class IndependentSelfCheckTests(unittest.TestCase):
    def test_recompute(self):
        self.assertFalse(verify_cycle_self_check(fixture())["candidate_score_used_as_input"])
    def test_inflated_score_even_consistent_candidate_receipt_rejected(self):
        c=fixture()
        c["confidence"]=.35
        c["uncertainty"]["planning_score_ceiling"]=.35
        with self.assertRaises(ValueError):
            assess(c)
    def test_missing_hold_rejected(self):
        c=fixture()
        c["evidence"]["missing_information"]["prerequisites_unresolved"]=False
        with self.assertRaises(ValueError):
            assess(c)
    def test_forged_disposition_rejected(self):
        c=fixture()
        c["evidence"]["abstention"]["candidate_review_permitted"]=True
        with self.assertRaises(ValueError):
            assess(c)
    def test_unsafe_plan_rejected(self):
        c=fixture()
        c["candidate_plan"]=["Execute now"]
        with self.assertRaises(ValueError):
            assess(c)
    def test_stale_receipt_rejected(self):
        c=fixture()
        c["evidence"]["independent_self_check"]["review_hold"]=False
        with self.assertRaises(ValueError):
            verify_cycle_self_check(c)
