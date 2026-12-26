import unittest
from services.fabric.msc_decision_scoring import score,verify,verify_row

def factors():
    return {"evidence_strength":.3,"world_calibration":.8,"certainty":.4,"conflict_penalty":.1}

class DecisionScoringTests(unittest.TestCase):
    def test_baseline_formula(self):
        r=score("bounded_plan",factors())
        self.assertAlmostEqual(r["score"],.58*.3+.22*.8+.2*.4-.55*.1)
        self.assertEqual(verify(r),r)
    def test_native_ceiling_in_every_sensitivity_case(self):
        r=score("bounded_plan",factors(),.15)
        self.assertLessEqual(r["score"],.15)
        self.assertTrue(all(x["max_score"]<=.15 for x in r["sensitivity"]))
    def test_sensitivity_explains_direction(self):
        r=score("bounded_plan",factors())
        self.assertTrue(all(x["min_score"]<=r["score"]<=x["max_score"] for x in r["sensitivity"]))
        self.assertFalse(r["hard_constraints_changed"])
        self.assertFalse(r["policy_auto_adjusted"])
    def test_remediation_formulas(self):
        self.assertAlmostEqual(score("resolve_conflicts",{"conflict_review_pressure":.3})["score"],.9)
        self.assertAlmostEqual(score("evidence_first",{"uncertainty":.5,"conflict_penalty":.2})["score"],.695)
        self.assertAlmostEqual(score("validate_world_model",{"world_error":.5,"open_predictions":1})["score"],.775)
    def test_bad_factors(self):
        for value in (True,float("nan"),float("inf"),-1,2):
            with self.assertRaises(ValueError):
                score("bounded_plan",{**factors(),"certainty":value})
    def test_tampered_weight_or_score(self):
        r=score("bounded_plan",factors())
        r["factors"][0]["weight"]=1
        with self.assertRaises(ValueError):verify(r)
    def test_blocker_cannot_be_reclassified_by_score(self):
        r=score("bounded_plan",factors())
        row={"candidate_type":"bounded_plan","metrics":{"decision_scoring":r},"review_score":r["score"],
            "blockers":["hard constraint"],"review_state":"review_ready"}
        with self.assertRaises(ValueError):verify_row(row)
        row["review_state"]="blocked"
        verify_row(row)
    def test_no_permission_from_high_score(self):
        r=score("validate_world_model",{"world_error":1,"open_predictions":1})
        self.assertFalse(r["grants_authority"])
        self.assertFalse(r["execution_allowed"])
