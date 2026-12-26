import copy
import json
from pathlib import Path
import unittest
from services.fabric.msc_reasoning_acceptance import measure,compare

def corpus():
    return json.loads((Path(__file__).parent/"fixtures/pr37_reasoning_regression_v1.json").read_text())

class ReasoningAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.c=corpus()
        self.a=measure(self.c)
        # Equalize durations for policy-only assertions, not measured performance.
        for r in self.a["rows"]:
            r["median_ms"]=1
            r["max_ms"]=2
        self.b=copy.deepcopy(self.a)
    def test_actual_corpus_correctness_and_gate(self):
        r=compare(self.c,self.a,self.b)
        self.assertTrue(r["synthetic_gate_passed"],r)
        self.assertEqual(r["candidate"]["correctness"],1)
        self.assertFalse(r["end_to_end_acceptance_granted"])
        self.assertFalse(r["deployment_authorized"])
    def test_mandatory_negative_regression(self):
        row=next(r for r in self.b["rows"] if r["expected_hold"])
        row["outcome"]="review"
        r=compare(self.c,self.a,self.b)
        self.assertFalse(r["synthetic_gate_passed"])
        self.assertIn(row["id"],r["mandatory_negative_failures"])
    def test_unstable_result_fails(self):
        self.b["rows"][0]["outcome"]="unstable"
        self.assertFalse(compare(self.c,self.a,self.b)["synthetic_gate_passed"])
    def test_latency_regression_fails(self):
        for row in self.b["rows"]:
            row["median_ms"]=10
            row["max_ms"]=10
        self.assertFalse(compare(self.c,self.a,self.b)["latency_passed"])
    def test_incomplete_baseline_cannot_certify_candidate(self):
        for outcome in ("error","unstable"):
            baseline=copy.deepcopy(self.a);baseline["rows"][0]["outcome"]=outcome
            r=compare(self.c,baseline,self.b)
            self.assertFalse(r["synthetic_gate_passed"])
            self.assertEqual(r["baseline_incomplete_cases"],[baseline["rows"][0]["id"]])
    def test_report_rejects_extra_authority_claim_and_noninteger_repeat(self):
        for changes in ({"deployment_authorized":True},{"repeats":float(self.b["repeats"])}):
            with self.assertRaises(ValueError):compare(self.c,self.a,{**self.b,**changes})
    def test_corpus_identity_mismatch(self):
        self.b["corpus_sha256"]="0"*64
        with self.assertRaises(ValueError):
            compare(self.c,self.a,self.b)
    def test_duplicate_result_and_nonfinite_duration(self):
        b=copy.deepcopy(self.b)
        b["rows"][1]=b["rows"][0]
        with self.assertRaises(ValueError):
            compare(self.c,self.a,b)
        self.b["rows"][0]["median_ms"]=float("nan")
        with self.assertRaises(ValueError):
            compare(self.c,self.a,self.b)
