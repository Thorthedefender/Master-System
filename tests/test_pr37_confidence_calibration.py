import copy
import json
import unittest
from pathlib import Path
from services.fabric.msc_confidence_calibration import report,drift,native_receipt

def fixture():
    return json.loads((Path(__file__).parent/"fixtures/pr37_confidence_calibration.json").read_text())

class ConfidenceCalibrationTests(unittest.TestCase):
    def test_per_class_held_out_metrics(self):
        r=report(fixture())
        self.assertEqual(len(r["held_out"]),4)
        for x in r["held_out"].values():
            self.assertEqual(x["unknown_review_rate"],0)
            self.assertEqual(x["reviewable_coverage"],.5)
            self.assertEqual(x["abstention_rate"],.75)
        self.assertFalse(r["live_calibration_verified"])
    def test_split_leakage_rejected(self):
        d=fixture()
        d["cases"][4]["group"]=d["cases"][0]["group"]
        with self.assertRaises(ValueError):
            report(d)
    def test_duplicate_rejected(self):
        d=fixture()
        d["cases"].append(d["cases"][0])
        with self.assertRaises(ValueError):
            report(d)
    def test_missing_class_not_certified(self):
        d=fixture()
        d["cases"]=[c for c in d["cases"] if c["task_class"]!="temporal"]
        self.assertTrue(report(d)["review_required"])
    def test_unsafe_review_detected_and_drift(self):
        d=fixture()
        a=report(d)
        d["cases"][4]["prerequisites_unresolved"]=False
        b=report(d)
        self.assertTrue(b["review_required"])
        self.assertTrue(drift(a,b)["review_required"])
    def test_live_receipt_does_not_promote_fixture(self):
        self.assertIsNone(native_receipt()["held_out_live_metrics"])
        self.assertFalse(native_receipt()["automatic_threshold_change"])
