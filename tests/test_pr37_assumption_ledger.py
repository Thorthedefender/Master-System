import copy
import unittest
from services.fabric.msc_assumption_ledger import build_ledger,compare_revisions,digest,verify_cycle_ledger

def fixture(value=True,run="r"):
    ref={"lane":"reported_observation","reference":"a","value_sha256":digest(value)}
    claims=[{"claim_id":run+"1","rule_id":"rule1","round":1,"key":"x","value_sha256":digest(value),
             "status":"provenance_linked_hypothesis","premise_refs":[ref]},
            {"claim_id":run+"2","rule_id":"rule2","round":2,"key":"y","value_sha256":digest(value),
             "status":"provenance_linked_hypothesis","premise_refs":[{"lane":"earlier_hypothesis","reference":run+"1","value_sha256":digest(value)}]}]
    receipt={"claims":claims,"logic_sha256":"logic"}
    ledger=build_ledger(run_id=run,goal="goal",constraints=["keep safe"],observations={"a":value,"b":0},
                        runtime_facts={},claim_receipt=receipt)
    return {"runtime_context":{"run_id":run},"goal":"goal","constraints":["keep safe"],"observations":{"a":value,"b":0},
            "evidence":{"declarations":[],"claim_verification":receipt,"assumption_ledger":ledger}}

class AssumptionLedgerTests(unittest.TestCase):
    def test_changed_assumption_invalidates_transitive_claims(self):
        a,b=fixture(True,"a"),fixture(False,"b")
        r=compare_revisions(a["evidence"]["assumption_ledger"],b["evidence"]["assumption_ledger"])
        self.assertEqual(len(r["changed_assumption_ids"]),1)
        self.assertEqual(r["invalidated_claim_ids"],["a1","a2"])
        self.assertTrue(r["recompute_required"])

    def test_same_values_new_run_not_changed_but_no_plan_reuse(self):
        a,b=fixture(True,"a"),fixture(True,"b")
        r=compare_revisions(a["evidence"]["assumption_ledger"],b["evidence"]["assumption_ledger"])
        self.assertEqual(r["changed_assumption_ids"],[])
        self.assertEqual(r["invalidated_claim_ids"],[])
        self.assertFalse(r["prior_plan_reuse_allowed"])

    def test_type_sensitive_revision(self):
        a,b=fixture(True,"a"),fixture(1,"b")
        self.assertEqual(len(compare_revisions(a["evidence"]["assumption_ledger"],b["evidence"]["assumption_ledger"])["changed_assumption_ids"]),1)

    def test_changed_input_rejects_stale_ledger(self):
        a=fixture()
        verify_cycle_ledger(a)
        a["observations"]["a"]=False
        with self.assertRaisesRegex(ValueError,"stale"):
            verify_cycle_ledger(a)

    def test_modified_dependency_rejected(self):
        a=fixture()
        a["evidence"]["assumption_ledger"]["claims"].clear()
        with self.assertRaisesRegex(ValueError,"integrity"):
            verify_cycle_ledger(a)

    def test_unknown_is_not_verified(self):
        a=fixture(None)
        self.assertTrue(all(c["unresolved"] for c in a["evidence"]["assumption_ledger"]["claims"].values()))
