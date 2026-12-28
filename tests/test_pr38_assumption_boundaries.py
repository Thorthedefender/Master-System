import unittest
from test_pr37_assumption_ledger import fixture
from services.fabric.msc_assumption_ledger import build_ledger,digest,compare_revisions,verify_cycle_ledger

class AssumptionBoundaries(unittest.TestCase):
    def test_parent_revision_mismatch_remains_unresolved(self):
        cycle=fixture()
        receipt=cycle["evidence"]["claim_verification"]
        receipt["claims"][1]["premise_refs"][0]["value_sha256"]=digest(False)
        ledger=build_ledger(run_id="r",goal=cycle["goal"],constraints=cycle["constraints"],
            observations=cycle["observations"],runtime_facts={},claim_receipt=receipt)
        by_id={c["claim_id"]:c for c in ledger["claims"].values()}
        self.assertFalse(by_id["r1"]["unresolved"])
        self.assertTrue(by_id["r2"]["unresolved"])

    def test_duplicate_declaration_is_not_silently_collapsed(self):
        cycle=fixture()
        cycle["evidence"]["declarations"]=[{"key":"fixture","value":False},{"key":"fixture","value":True}]
        cycle["evidence"]["assumption_ledger"]=build_ledger(run_id="r",goal=cycle["goal"],
            constraints=cycle["constraints"],observations=cycle["observations"],runtime_facts={"fixture":True},
            claim_receipt=cycle["evidence"]["claim_verification"])
        with self.assertRaisesRegex(ValueError,"assumption_ledger_integrity"):
            verify_cycle_ledger(cycle)

    def test_non_historical_receipt_held_even_with_new_digest(self):
        cycle=fixture()
        original=cycle["evidence"]["assumption_ledger"]
        changed={**original,"historical_snapshot_only":False}
        changed["revision"]=digest({k:v for k,v in changed.items() if k!="revision"})
        with self.assertRaisesRegex(ValueError,"assumption_ledger_integrity"):
            compare_revisions(original,changed)
