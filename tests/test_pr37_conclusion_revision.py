import unittest
from services.fabric.msc_assumption_ledger import build_ledger
from services.fabric.msc_conclusion_revision import snapshot,compare,verify_cycle_revision

def fixture(run="a",value=1,score=.25,rule="r",project="legacy-shared"):
    ev={"claim_verification":{"claims":[],"logic_sha256":"logic"},
        "abstention":{"disposition":"abstain"},"step_consistency":{"invalidated_keys":[]}}
    ev["assumption_ledger"]=build_ledger(run_id=run,goal="review",constraints=[],observations={"x":value},
        runtime_facts={},claim_receipt=ev["claim_verification"])
    c={"cycle_id":run,"runtime_context":{"run_id":run,"project":project,"principal":"local","policy_revision":"v1"},
        "goal":"review","constraints":[],"confidence":score,"candidate_plan":["Review."],"contradiction_graph":{"count":0},
        "logic":{"rule_set_projection":{"sha256":rule},"rule_replay_snapshot":{"engine":"engine"}},
        "context_manifest":{"scope":"legacy-shared","scope_admission_checked":True,"items":[{"lane":"observation","reference":"x","observed_projection_sha256":str(value)}]},
        "evidence":ev}
    ev["conclusion_revision"]=snapshot(c)
    return c

class ConclusionRevisionTests(unittest.TestCase):
    def test_same_material_outcome_different_run(self):
        r=compare(fixture("a"),fixture("b"))
        self.assertFalse(r["material_outcome_changed"])
        self.assertEqual(r["observed_change_factors"],[])
    def test_evidence_and_score_change(self):
        r=compare(fixture("a"),fixture("b",2,.15))
        self.assertTrue(r["material_outcome_changed"])
        self.assertEqual(len(r["changed_source_addresses"]),1)
        self.assertIn("assumption_revision_changed",r["observed_change_factors"])
        self.assertFalse(r["causal_attribution_verified"])
    def test_rule_revision_changed(self):
        self.assertTrue(compare(fixture("a"),fixture("b",rule="new"))["rule_revision_changed"])
    def test_scope_and_objective_mismatch_rejected(self):
        for b in (fixture("b",project="other"),fixture("a")):
            with self.assertRaises(ValueError):
                compare(fixture("a"),b)
    def test_stale_snapshot_rejected(self):
        c=fixture()
        c["confidence"]=.1
        with self.assertRaises(ValueError):
            verify_cycle_revision(c)
    def test_unexplained_change_not_fabricated(self):
        r=compare(fixture("a"),fixture("b",score=.1))
        self.assertIn("outcome_change_unexplained_by_compared_inputs",r["observed_change_factors"])
