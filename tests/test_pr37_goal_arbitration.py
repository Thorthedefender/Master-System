import unittest
from services.fabric.msc_goal_arbitration import assess,propose,SCHEMA
from services.fabric.msc_multi_goal_context import SCHEMA as GOALS

def fixture():
    return {"goal_requests":{"schema":GOALS,"goals":[
        {"id":"a","objective":"Review A","observation_refs":[],"targets":{"setting":1}},
        {"id":"b","objective":"Review B","observation_refs":[],"targets":{"setting":2}}]},
        "goal_resource_claims":{"schema":SCHEMA,"resources":[
        {"resource_id":"storage","capacity":10,"claims":[{"goal_id":"a","mode":"exclusive","units":6},
        {"goal_id":"b","mode":"shared","units":6}]}]}}
def run(o,scoped=True):return assess("Review",o,[],scoped)
class GoalArbitrationTests(unittest.TestCase):
    def test_target_capacity_and_exclusive_conflicts(self):
        r=run(fixture())
        self.assertEqual({x["kind"] for x in r["conflicts"]},{"incompatible_target","reported_capacity_exceeded","exclusive_resource_contention"})
        self.assertTrue(r["review_hold"])
        self.assertTrue(all(x["winner"] is None for x in r["conflicts"]))
    def test_identical_target_still_requires_review(self):
        o=fixture();o["goal_requests"]["goals"][1]["targets"]["setting"]=1
        self.assertIn("shared_target_requires_review",{r["kind"] for r in run(o)["conflicts"]})
    def test_shared_capacity_fit_not_native_lock(self):
        o=fixture();r=o["goal_resource_claims"]["resources"][0];r["capacity"]=12;r["claims"][0]["mode"]="shared"
        result=run(o)
        self.assertEqual({x["kind"] for x in result["conflicts"]},{"incompatible_target"})
        self.assertFalse(result["resource_lock_acquired"])
    def test_no_claims_unknown_not_zero(self):
        o=fixture();del o["goal_resource_claims"]
        self.assertEqual(run(o)["goals_without_resource_claims"],["a","b"])
    def test_bad_claims_rejected(self):
        for n in (True,0,-1,1.2):
            o=fixture();o["goal_resource_claims"]["resources"][0]["claims"][0]["units"]=n
            with self.assertRaises(ValueError):run(o)
    def test_duplicate_goal_claim_rejected(self):
        o=fixture();r=o["goal_resource_claims"]["resources"][0];r["claims"].append(dict(r["claims"][0]))
        with self.assertRaises(ValueError):run(o)
    def test_pinned_proposal_does_not_resolve(self):
        r=run(fixture());request={"arbitration_sha256":r["arbitration_sha256"],"conflict_id":r["conflicts"][0]["conflict_id"],"preferred_goal_id":"a"}
        p=propose(r,request)
        self.assertFalse(p["conflict_resolved"]);self.assertFalse(p["execution_allowed"])
        with self.assertRaises(ValueError):propose(r,{**request,"preferred_goal_id":"c"})
        with self.assertRaises(ValueError):propose(r,{**request,"arbitration_sha256":"0"*64})
    def test_no_multi_goal_no_hold(self):
        self.assertFalse(run({})["review_hold"])
