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

    def test_cross_matrix_fairness_without_safety_inversion(self):
        from services.fabric.msc_priority_policy import fair_queue
        matrices=[{"matrix_id":"a","candidates":[row("evidence_first",.1),row("resolve_conflicts",.9)]},
            {"matrix_id":"b","candidates":[row("evidence_first",.8),row("bounded_plan",1,"blocked")]}]
        for group in matrices:
            for item in group["candidates"]:
                item["candidate_id"]=group["matrix_id"]+item["candidate_id"]
        q=fair_queue(matrices,limit=4)
        self.assertEqual([v["matrix_id"] for v in q["selected"][:2]],["a","b"])
        self.assertEqual(q["selected"][-1]["tier"],4)
        self.assertTrue(q["safety_tiers_preserved"])
        self.assertFalse(q["execution_allowed"])
    def test_cursors_only_rotate_within_tier(self):
        from services.fabric.msc_priority_policy import fair_queue
        mats=[]
        for mid in ("a","b","c"):
            item=row("evidence_first",.5);item["candidate_id"]=mid
            mats.append({"matrix_id":mid,"candidates":[item]})
        q=fair_queue(mats,after_matrix="b",limit=2)
        self.assertEqual([x["matrix_id"] for x in q["selected"]],["c","a"])
        self.assertTrue(q["truncated"])
    def test_fair_queue_rejects_duplicate_matrix_and_bad_receipt(self):
        from services.fabric.msc_priority_policy import fair_queue
        item=row("evidence_first",.5)
        m={"matrix_id":"a","candidates":[item]}
        with self.assertRaises(ValueError):fair_queue([m,m])
        item["metrics"]["review_priority"]["tier"]=4
        with self.assertRaises(ValueError):fair_queue([m])

    def test_numeric_aliases_and_oversized_scores_denied(self):
        r=row("bounded_plan",.5,hold=False)
        r["metrics"]["review_priority"]["tier"]=True
        with self.assertRaises(ValueError):ordered([r])
        r=row("bounded_plan",10**1000)
        with self.assertRaises(ValueError):ordered([r])

    def test_duplicate_candidate_identity_across_matrices_denied(self):
        from services.fabric.msc_priority_policy import fair_queue
        a=row("evidence_first",.5)
        with self.assertRaises(ValueError):ordered([a,a])
        with self.assertRaises(ValueError):fair_queue([{"matrix_id":"a","candidates":[a]},
            {"matrix_id":"b","candidates":[a]}])
