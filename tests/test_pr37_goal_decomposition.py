import unittest
from services.fabric.msc_goal_decomposition import assess,normalize_tree,SCHEMA,FIELD
from services.fabric.msc_goal_normalization import SCHEMA as GOAL_SCHEMA

def node(gid,parent,required,fact):
    return {"id":gid,"parent":parent,"required":required,"outcome":"Assess "+fact,
            "completion_checks":[{"fact":fact,"op":"eq","value":True}]}

def fixture():
    return {"goal_contract":{"schema":GOAL_SCHEMA,"outcome":"Assess system readiness","scope":"legacy-shared",
        "effect":"read_only","permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
        FIELD:{"schema":SCHEMA,"nodes":[node("a","root",True,"health"),node("b","a",True,"storage"),
            node("c","root",False,"extra")]}}

def run(obs,facts):
    return assess("Assess readiness",obs,[],True,facts)

class GoalDecompositionTests(unittest.TestCase):
    def test_required_grandchild_blocks_root(self):
        r=run(fixture(),{"ready":True,"health":True,"storage":False,"extra":True})
        self.assertTrue(r["review_hold"])
        self.assertEqual(r["root"]["blocked_required_children"],["a"])
        self.assertFalse(r["root"]["projected_completion_matched"])
    def test_optional_child_does_not_block(self):
        r=run(fixture(),{"ready":True,"health":True,"storage":True,"extra":False})
        self.assertTrue(r["root"]["projected_completion_matched"])
        self.assertFalse(r["review_hold"])
        self.assertFalse(r["actual_parent_completion_verified"])
    def test_parent_own_conditions_required(self):
        r=run(fixture(),{"ready":False,"health":True,"storage":True,"extra":True})
        self.assertTrue(r["review_hold"])
    def test_unknown_required_child_holds(self):
        self.assertTrue(run(fixture(),{"ready":True,"health":True})["review_hold"])
    def test_cycle_orphan_duplicate_rejected(self):
        for kind in ("cycle","orphan","duplicate"):
            obs=fixture()
            nodes=obs[FIELD]["nodes"]
            if kind=="cycle": nodes[0]["parent"]="b"
            elif kind=="orphan": nodes[0]["parent"]="missing"
            else: nodes.append(nodes[0])
            with self.assertRaises(ValueError):
                run(obs,{})
    def test_root_contract_required(self):
        obs=fixture()
        del obs["goal_contract"]
        with self.assertRaises(ValueError):
            run(obs,{})
    def test_action_intent_held(self):
        obs=fixture()
        obs[FIELD]["nodes"][0]["outcome"]="Deploy the component"
        self.assertTrue(run(obs,{"ready":True,"health":True,"storage":True})["review_hold"])
    def test_legacy_no_decomposition(self):
        r=run({}, {})
        self.assertFalse(r["declared"])
        self.assertFalse(r["actual_parent_completion_verified"])
