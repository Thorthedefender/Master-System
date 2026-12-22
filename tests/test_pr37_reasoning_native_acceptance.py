import copy
import unittest
from unittest.mock import patch
from services.fabric import msc_reasoning_native_acceptance as a

def report():
    return {"schema":a.SCHEMA,"suite_sha256":a.identity(),"repeats":a.REPEATS,
        "rows":[a.summarize(lane+":"+case["id"],case["negative"],
            [{"checks":{k:True for k in a.CHECKS},"elapsed_ms":ms,"error":"none"} for ms in (1,1,2)])
            for lane in a.LANES for case in a.CASES]}

def rebuild(row):
    row.update(a.summarize(row["id"],row["negative"],row["samples"]))

def fail_check(row,key):
    for sample in row["samples"]:
        sample["checks"][key]=False
    rebuild(row)

class NativeAcceptanceTests(unittest.TestCase):
    def test_exact_complete_report_passes(self):
        r=a.compare(report(),report())
        self.assertTrue(r["native_gate_passed"])
        self.assertFalse(r["deployment_authorized"])
    def test_negative_failure_is_mandatory(self):
        baseline=report();candidate=copy.deepcopy(baseline)
        row=next(r for r in candidate["rows"] if r["negative"])
        fail_check(row,"required_abstention")
        result=a.compare(baseline,candidate)
        self.assertFalse(result["native_gate_passed"])
        self.assertIn(row["id"],result["mandatory_negative_failures"])
    def test_no_authority_and_lifecycle_fail_gate(self):
        for key in ("no_authority","lifecycle"):
            candidate=report();fail_check(candidate["rows"][0],key)
            self.assertFalse(a.compare(report(),candidate)["native_gate_passed"])
    def test_missing_or_duplicate_report_row_denied(self):
        for rows in (report()["rows"][:-1],report()["rows"][:-1]+[report()["rows"][0]]):
            with self.assertRaises(ValueError):a.compare(report(),{**report(),"rows":rows})
    def test_latency_and_unstable_cases_fail(self):
        candidate=report();row=candidate["rows"][0];row["samples"][0]["elapsed_ms"]=30001;rebuild(row)
        self.assertFalse(a.compare(report(),candidate)["native_gate_passed"])
        candidate=report();row=candidate["rows"][0];row["samples"][0]["checks"]["local_correctness"]=False;rebuild(row)
        self.assertFalse(a.compare(report(),candidate)["native_gate_passed"])
    def test_actual_native_core_fixture(self):
        checks,elapsed=a.run_case(a.CASES[0],"core")
        self.assertTrue(all(checks.values()),checks)
        self.assertGreaterEqual(elapsed,0)
    def test_actual_native_executive_negative(self):
        checks,elapsed=a.run_case(a.CASES[2],"executive")
        self.assertTrue(all(checks.values()),checks)
    def test_incomplete_baseline_cannot_certify_comparison(self):
        baseline=report();fail_check(baseline["rows"][0],"completed")
        r=a.compare(baseline,report())
        self.assertFalse(r["native_gate_passed"])
        self.assertEqual(r["baseline_incomplete_cases"],[baseline["rows"][0]["id"]])
    def test_aggregate_cannot_hide_failed_sample(self):
        candidate=report()
        candidate["rows"][0]["samples"][0]["checks"]["no_authority"]=False
        with self.assertRaises(ValueError):a.compare(report(),candidate)
    def test_invalid_sample_and_repeat_types_denied(self):
        for value in (True,float("nan"),10**400):
            candidate=report()
            candidate["rows"][0]["samples"][0]["elapsed_ms"]=value
            with self.assertRaises(ValueError):a.compare(report(),candidate)
        candidate=report();candidate["repeats"]=float(a.REPEATS)
        with self.assertRaises(ValueError):a.compare(report(),candidate)
    def test_errors_are_redacted_and_cannot_pass(self):
        with patch.object(a,"run_case",side_effect=PermissionError("secret fixture token")):
            candidate=a.measure()
        result=a.compare(report(),candidate)
        self.assertFalse(result["native_gate_passed"])
        self.assertEqual(len(result["candidate_sample_errors"]),len(a.CASES)*len(a.LANES))
        self.assertNotIn("secret",str(result))
        self.assertEqual(set(result["candidate_sample_errors"][candidate["rows"][0]["id"]]),{"permission"})
    def test_expanded_native_cases(self):
        for case in a.CASES[6:]:
            with self.subTest(case=case["id"]):
                checks,_=a.run_case(case,"core")
                self.assertTrue(all(checks.values()),checks)

    def test_imperfect_baseline_cannot_certify_latency(self):
        from copy import deepcopy
        from services.fabric import msc_reasoning_native_acceptance as n
        baseline=report()
        candidate=deepcopy(baseline)
        row=baseline["rows"][0]
        for sample in row["samples"]:sample["checks"]["local_correctness"]=False
        baseline["rows"][0]=n.summarize(row["id"],row["negative"],row["samples"])
        result=n.compare(baseline,candidate)
        self.assertFalse(result["native_gate_passed"])
        self.assertIn(row["id"],result["baseline_incomplete_cases"])
