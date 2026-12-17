import copy
import unittest
from services.fabric import msc_reasoning_native_acceptance as a

def report():
    return {"schema":a.SCHEMA,"suite_sha256":a.identity(),"repeats":a.REPEATS,
        "rows":[{"id":lane+":"+case["id"],"negative":case["negative"],"checks":{k:True for k in a.CHECKS},
            "stable":True,"median_ms":1,"max_ms":2} for lane in a.LANES for case in a.CASES]}

class NativeAcceptanceTests(unittest.TestCase):
    def test_exact_complete_report_passes(self):
        r=a.compare(report(),report())
        self.assertTrue(r["native_gate_passed"])
        self.assertFalse(r["deployment_authorized"])
    def test_negative_failure_is_mandatory(self):
        baseline=report();candidate=copy.deepcopy(baseline)
        row=next(r for r in candidate["rows"] if r["negative"])
        row["checks"]["required_abstention"]=False
        result=a.compare(baseline,candidate)
        self.assertFalse(result["native_gate_passed"])
        self.assertIn(row["id"],result["mandatory_negative_failures"])
    def test_no_authority_and_lifecycle_fail_gate(self):
        for key in ("no_authority","lifecycle"):
            candidate=report();candidate["rows"][0]["checks"][key]=False
            self.assertFalse(a.compare(report(),candidate)["native_gate_passed"])
    def test_missing_or_duplicate_report_row_denied(self):
        for rows in (report()["rows"][:-1],report()["rows"][:-1]+[report()["rows"][0]]):
            with self.assertRaises(ValueError):a.compare(report(),{**report(),"rows":rows})
    def test_latency_and_unstable_cases_fail(self):
        candidate=report();candidate["rows"][0]["max_ms"]=30001
        self.assertFalse(a.compare(report(),candidate)["native_gate_passed"])
        candidate=report();candidate["rows"][0]["stable"]=False
        self.assertFalse(a.compare(report(),candidate)["native_gate_passed"])
    def test_actual_native_core_fixture(self):
        checks,elapsed=a.run_case(a.CASES[0],"core")
        self.assertTrue(all(checks.values()),checks)
        self.assertGreaterEqual(elapsed,0)
    def test_actual_native_executive_negative(self):
        checks,elapsed=a.run_case(a.CASES[2],"executive")
        self.assertTrue(all(checks.values()),checks)
    def test_incomplete_baseline_cannot_certify_comparison(self):
        baseline=report();baseline["rows"][0]["checks"]["completed"]=False
        r=a.compare(baseline,report())
        self.assertFalse(r["native_gate_passed"])
        self.assertEqual(r["baseline_incomplete_cases"],[baseline["rows"][0]["id"]])
