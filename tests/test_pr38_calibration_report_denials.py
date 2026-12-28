import copy
import unittest
from test_pr37_confidence_calibration import fixture
from services.fabric.msc_confidence_calibration import report,drift

class CalibrationReportDenials(unittest.TestCase):
    def test_invalid_report_status_or_rate_held(self):
        a=report(fixture())
        for field,value in (("review_required",None),("automatic_threshold_change",True),
                            ("live_calibration_verified",True)):
            with self.assertRaisesRegex(ValueError,"incompatible_calibration_report"):
                drift(a,{**a,field:value})
        for value in (False,2,float("nan")):
            b=copy.deepcopy(a)
            b["held_out"]["retrieval"]["unknown_review_rate"]=value
            with self.assertRaisesRegex(ValueError,"incompatible_calibration_report"):
                drift(a,b)

    def test_same_valid_synthetic_report_does_not_modify_policy(self):
        a=report(fixture())
        r=drift(a,a)
        self.assertFalse(r["automatic_threshold_change"])
        self.assertFalse(r["grants_authority"])

    def test_empty_group_identity_rejected(self):
        d=fixture()
        d["cases"][0]["group"]=" "
        with self.assertRaisesRegex(ValueError,"duplicate_or_invalid_case"):
            report(d)
