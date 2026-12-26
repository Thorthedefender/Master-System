import unittest
from services.fabric import msc_multi_goal_context as g
from services.fabric import msc_rule_revision_replay as r
from tests.test_pr37_multi_goal_context import fixture

def rule(rid,key,value,target,out):
    return {"rule_id":rid,"name":rid,"priority":10,"enabled":True,"builtin":False,
            "when":[{"fact":key,"op":"eq","value":value}],"then":{target:out}}

class IndependentGoalTests(unittest.TestCase):
    def logical(self,obs,rules=None):
        rules=rules if rules is not None else [rule("a","a",True,"state",True),rule("b","b",2,"state",False),
            rule("leak","a",True,"b",2),rule("unsafe","a",True,"may_execute",True)]
        seed={"a":obs.get("a"),"b":obs.get("b")}
        snapshot=r.pin(seed,rules,8,set(seed),lambda k:True,True)
        return {**r.compute(snapshot),"rule_replay_snapshot":snapshot}
    def evaluate(self,obs=None,constraints=None,rules=None):
        obs=fixture() if obs is None else obs
        return g.infer("review",obs,constraints or [],self.logical(obs,rules))
    def test_isolated_native_inference_and_cross_goal_conflict(self):
        out=self.evaluate();rows=out["independent_inference"]["goals"]
        self.assertEqual(rows[0]["candidate_derivations"],{"state":True})
        self.assertEqual(rows[1]["candidate_derivations"],{"state":False})
        self.assertTrue(out["independent_inference_performed"])
        self.assertTrue(out["independent_inference"]["all_contexts_evaluated"])
        self.assertEqual(out["independent_inference"]["cross_goal_conflicts"][0]["target_ref"],"state")
        self.assertIsNone(out["independent_inference"]["cross_goal_conflicts"][0]["winner"])
        self.assertFalse(out["combined_derivation_allowed"])
    def test_inferred_conflict_without_declared_targets(self):
        obs=fixture()
        for goal in obs[g.FIELD]["goals"]:goal["targets"]={}
        out=self.evaluate(obs)
        self.assertEqual(out["conflicts"],[])
        self.assertEqual(len(out["independent_inference"]["cross_goal_conflicts"]),1)
    def test_targets_never_seed_premises(self):
        obs=fixture()
        out=self.evaluate(obs,rules=[rule("target","state",True,"promoted",True)])
        self.assertTrue(all(not row["candidate_derivations"] for row in out["independent_inference"]["goals"]))
    def test_shared_constraints_checked_in_each_local_projection(self):
        c='hard:{"fact":"state","op":"eq","value":true}'
        rows=self.evaluate(constraints=[c])["independent_inference"]["goals"]
        self.assertEqual(rows[0]["constraint_check"]["checks"][0]["status"],"satisfied_in_projection")
        self.assertEqual(rows[1]["constraint_check"]["checks"][0]["status"],"violated")
    def test_missing_or_held_evidence_never_infers(self):
        obs=fixture();obs[g.FIELD]["goals"][0]["observation_refs"]=["identity_id","missing"]
        out=self.evaluate(obs)
        first=out["independent_inference"]["goals"][0]
        self.assertEqual(first["status"],"HELD_MISSING_EVIDENCE")
        self.assertIsNone(first["snapshot_sha256"])
        self.assertEqual(first["candidate_derivations"],{})
    def test_local_conflict_holds_all_derived_values(self):
        rows=self.evaluate(rules=[rule("one","a",True,"state",True),rule("two","a",True,"state",False)])["independent_inference"]["goals"]
        self.assertEqual(rows[0]["status"],"HELD_LOCAL_CONFLICT_OR_LIMIT")
        self.assertEqual(rows[0]["candidate_derivations"],{})
        self.assertEqual(rows[0]["local_contested_keys"],["state"])
    def test_replay_rejects_tampered_isolated_result(self):
        obs=fixture();logical=self.logical(obs)
        receipt=g.infer("review",obs,[],logical)
        cycle={"goal":"review","observations":obs,"constraints":[],"logic":logical,
               "evidence":{"multi_goal_context":receipt,"missing_information":{"prerequisites_unresolved":True}}}
        self.assertEqual(g.verify_cycle_goals(cycle),receipt)
        receipt["independent_inference"]["goals"][0]["candidate_derivations"]["state"]=False
        with self.assertRaises(ValueError):g.verify_cycle_goals(cycle)
    def test_changed_rule_revision_rejects_receipt(self):
        obs=fixture();logical=self.logical(obs)
        logical["rule_set_projection"]["sha256"]="0"*64
        with self.assertRaises(ValueError):g.infer("review",obs,[],logical)
