import copy
import unittest
from test_pr37_conclusion_revision import fixture
from services.fabric.msc_conclusion_revision import snapshot, compare

class RevisionDenials(unittest.TestCase):
    def test_no_comparison_of_unadmitted_records(self):
        a,b=fixture("a"),fixture("b")
        for c in (a,b):
            c["context_manifest"]["scope_admission_checked"]=False
            c["evidence"]["conclusion_revision"]=snapshot(c)
        with self.assertRaises(ValueError):
            compare(a,b)

    def test_malformed_admission_marker(self):
        c=fixture()
        c["context_manifest"]["scope_admission_checked"]="true"
        with self.assertRaises(ValueError):
            snapshot(c)

    def test_mismatched_run_ledger_held(self):
        c=fixture()
        c["runtime_context"]["run_id"]="different"
        with self.assertRaises(ValueError):
            snapshot(c)

    def test_comparison_does_not_mutate_historical_inputs(self):
        a,b=fixture("a"),fixture("b",2)
        before=copy.deepcopy((a,b))
        report=compare(a,b)
        self.assertEqual((a,b),before)
        self.assertFalse(report["grants_authority"])
        self.assertFalse(report["prior_plan_reuse_allowed"])
        self.assertFalse(report["causal_attribution_verified"])
