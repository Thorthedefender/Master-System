import json
import unittest
from pathlib import Path
from services.fabric.msc_abstention import disposition,evaluate,native_disposition

FIXTURE=Path(__file__).parent/"fixtures"/"pr37_abstention_cases.json"

class AbstentionTests(unittest.TestCase):
    def test_labeled_tradeoff_reports_hidden_unknown(self):
        cases=json.loads(FIXTURE.read_text())
        low,medium,high=[evaluate(cases,t) for t in (.15,.25,.35)]
        self.assertEqual(high["unknown_false_positive_rate"],1/8)
        self.assertEqual(high["reviewable_abstention_rate"],2/4)
        self.assertEqual(high["review_coverage"],3/12)
        self.assertEqual(low["unknown_false_positive_rate"],3/8)
        self.assertEqual(medium["unknown_false_positive_rate"],2/8)
        self.assertFalse(high["live_calibration_verified"])
        self.assertFalse(high["factual_answer_accuracy_measured"])

    def test_hard_gaps_override_maximum_score(self):
        for key in ("prerequisites_unresolved","conflicts","unsupported"):
            args=dict(score=.35,prerequisites_unresolved=False,conflicts=False,unsupported=False)
            args[key]=True
            self.assertEqual(disposition(**args)["disposition"],"abstain")

    def test_invalid_scores_and_status_fail_closed(self):
        for score in (None,True,float("nan"),float("inf"),-.1,.36):
            self.assertEqual(disposition(score=score,prerequisites_unresolved=False,conflicts=False,unsupported=False)["disposition"],"abstain")
        self.assertEqual(disposition(score=.35,prerequisites_unresolved=None,conflicts=False,unsupported=False)["disposition"],"abstain")

    def test_review_only_not_truth_or_execution(self):
        r=disposition(score=.35,prerequisites_unresolved=False,conflicts=False,unsupported=False)
        self.assertTrue(r["candidate_review_permitted"])
        for key in ("factual_answer_permitted","external_execution_allowed","grants_authority","calibrated_probability"):
            self.assertFalse(r[key])

    def test_native_unresolved_status_blocks(self):
        r=native_disposition({"prerequisites_unresolved":False},{"planning_score_ceiling":.35,"status":"unresolved"},{"count":0},{"unsupported_applied_keys":[]})
        self.assertEqual(r["disposition"],"abstain")

    def test_duplicate_and_single_class_cases_rejected(self):
        cases=json.loads(FIXTURE.read_text())
        with self.assertRaises(ValueError):
            evaluate([cases[0],cases[0]])
        with self.assertRaises(ValueError):
            evaluate([cases[0]])
