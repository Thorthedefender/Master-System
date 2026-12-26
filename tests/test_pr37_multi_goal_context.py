import unittest
from services.fabric.msc_multi_goal_context import inspect,verify_cycle_goals,filter_goal_metadata,SCHEMA,FIELD,digest

def fixture():
    return {"a":True,"b":2,"identity_id":"private",FIELD:{"schema":SCHEMA,"goals":[
        {"id":"one","objective":"Review component A","observation_refs":["a"],"targets":{"state":True}},
        {"id":"two","objective":"Review component B","observation_refs":["b"],"targets":{"state":False}}]}}

class MultiGoalContextTests(unittest.TestCase):
    def test_separate_contexts_and_explicit_conflict(self):
        r=inspect("review",fixture(),["keep approval"])
        self.assertEqual([g["observation_refs"] for g in r["contexts"]],[["a"],["b"]])
        self.assertEqual(r["contexts"][0]["observation_projection_sha256"],digest({"a":True}))
        self.assertEqual(r["contexts"][1]["observation_projection_sha256"],digest({"b":2}))
        self.assertEqual(len(r["conflicts"]),1)
        self.assertIsNone(r["conflicts"][0]["winner"])
        self.assertTrue(r["review_hold"])
    def test_equal_target_values_not_conflict_but_still_held(self):
        obs=fixture()
        obs[FIELD]["goals"][1]["targets"]["state"]=True
        r=inspect("review",obs,[])
        self.assertEqual(r["conflicts"],[])
        self.assertTrue(r["review_hold"])
    def test_bool_and_number_distinguished(self):
        obs=fixture()
        obs[FIELD]["goals"][1]["targets"]["state"]=1
        self.assertEqual(len(inspect("review",obs,[])["conflicts"]),1)
    def test_held_identity_or_missing_observation_never_admitted(self):
        obs=fixture()
        obs[FIELD]["goals"][0]["observation_refs"]=["identity_id","missing"]
        r=inspect("review",obs,[])
        self.assertEqual(r["contexts"][0]["missing_or_held_refs"],["identity_id","missing"])
        self.assertEqual(r["contexts"][0]["observation_projection_sha256"],digest({}))
    def test_shared_constraints_never_dropped(self):
        r=inspect("review",fixture(),["constraint A","constraint B"])
        self.assertTrue(all(g["shared_constraints_sha256"]==digest(["constraint A","constraint B"]) for g in r["contexts"]))
    def test_invalid_duplicate_and_metadata_reference_rejected(self):
        for change in ("duplicate","metadata"):
            obs=fixture()
            if change=="duplicate":
                obs[FIELD]["goals"][1]["id"]="one"
            else:
                obs[FIELD]["goals"][1]["observation_refs"]=[FIELD]
            with self.assertRaises(ValueError):
                inspect("review",obs,[])
    def test_combined_derivation_and_stale_receipt_rejected(self):
        obs=fixture()
        c={"goal":"review","observations":obs,"constraints":[],"logic":{"trace":[]},
           "evidence":{"multi_goal_context":inspect("review",obs,[]),"missing_information":{"prerequisites_unresolved":True}}}
        verify_cycle_goals(c)
        c["logic"]["trace"]=[{"derived":{"state":True}}]
        with self.assertRaises(ValueError):
            verify_cycle_goals(c)
        c["logic"]["trace"]=[]
        c["constraints"]=["changed"]
        with self.assertRaises(ValueError):
            verify_cycle_goals(c)
    def test_single_goal_legacy_and_metadata_filter(self):
        self.assertFalse(inspect("review",{"a":1},[])["multiple_goals"])
        self.assertNotIn(FIELD,filter_goal_metadata(fixture()))
