import unittest
import itertools
from services.fabric.msc_priority_policy import priority,ordered

def row(kind,score,state="review_ready",hold=True,explicit=True):
    return {"candidate_id":kind,"candidate_type":kind,"review_score":score,"review_state":state,
            "metrics":{"review_priority":priority(kind,state,safety_hold=hold,explicit_objective=explicit)}}

class PriorityPolicyTests(unittest.TestCase):
    def test_safety_precedes_high_scoring_discretionary_work(self):
        rows=[row("validate_world_model",1),row("evidence_first",.1),row("resolve_conflicts",.2)]
        self.assertEqual([x["candidate_type"] for x in ordered(rows)],["resolve_conflicts","evidence_first","validate_world_model"])
    def test_blocked_candidate_never_top_over_reviewable(self):
        rows=[row("bounded_plan",1,"blocked"),row("validate_world_model",0)]
        self.assertEqual(ordered(rows)[0]["candidate_type"],"validate_world_model")
    def test_explicit_goal_before_discretionary(self):
        rows=[row("bounded_plan",.1,hold=False),row("validate_world_model",1,hold=False)]
        self.assertEqual(ordered(rows)[0]["candidate_type"],"bounded_plan")
    def test_tie_and_permutations(self):
        rows=[row("resolve_conflicts",.5),row("evidence_first",.5),row("validate_world_model",.9)]
        expected=ordered(rows)
        for permutation in itertools.permutations(rows):
            self.assertEqual(ordered(permutation),expected)
    def test_forged_tier_denied(self):
        r=row("bounded_plan",.9,"blocked")
        r["metrics"]["review_priority"]["tier"]=0
        with self.assertRaises(ValueError):
            ordered([r])
    def test_priority_not_authority(self):
        r=row("bounded_plan",1,hold=False)["metrics"]["review_priority"]
        self.assertFalse(r["owner_identity_verified"])
        self.assertFalse(r["execution_allowed"])
    def test_legacy_blocked_row_not_top(self):
        a,b=row("bounded_plan",1,"blocked"),row("evidence_first",0)
        a["metrics"]={};b["metrics"]={}
        self.assertEqual(ordered([a,b])[0],b)
