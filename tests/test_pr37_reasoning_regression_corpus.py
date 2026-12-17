import json
import unittest
from pathlib import Path
from services.fabric.msc_reasoning_regression_corpus import evaluate

def fixture():
    return json.loads((Path(__file__).parent/"fixtures/pr37_reasoning_regression_v1.json").read_text())

class ReasoningRegressionCorpusTests(unittest.TestCase):
    def test_pinned_cases_and_coverage(self):
        result=evaluate(fixture())
        self.assertEqual(len(result["results"]),18)
        self.assertTrue(result["coverage_complete"])
        self.assertTrue(result["all_passed"],result["results"])
        self.assertFalse(result["acceptance_granted"])
    def test_changed_label_fails(self):
        data=fixture()
        data["cases"][0]["expected_hold"]=False
        self.assertFalse(evaluate(data)["all_passed"])
    def test_duplicate_identity_rejected(self):
        data=fixture()
        data["cases"].append(data["cases"][0])
        with self.assertRaises(ValueError):
            evaluate(data)
    def test_missing_category_not_complete(self):
        data=fixture()
        data["cases"]=[x for x in data["cases"] if x["category"]!="injection"]
        self.assertFalse(evaluate(data)["coverage_complete"])
    def test_malformed_case_is_failure_without_raw_detail(self):
        data=fixture()
        data["cases"][0]["input"]={"marker":"private-marker"}
        r=evaluate(data)
        self.assertEqual(r["results"][0]["outcome"],"error")
        self.assertNotIn("private-marker",str(r))
    def test_reproducible_report(self):
        self.assertEqual(evaluate(fixture()),evaluate(fixture()))
