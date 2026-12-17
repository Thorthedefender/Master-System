import unittest
from services.fabric.msc_plan_graph import validate,SCHEMA,FIELD
from services.fabric.msc_goal_normalization import SCHEMA as GOAL_SCHEMA

def step(key,deps=(),required=True,goal="root"):
    return {"id":key,"goal_ref":goal,"required":required,"depends_on":list(deps),
            "capability_id":None,"capability_revision":None,"cost_ref":None,"risk_ref":None}

def fixture():
    return {"goal_contract":{"schema":GOAL_SCHEMA,"outcome":"Assess evidence","scope":"legacy-shared","effect":"read_only",
        "permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
        FIELD:{"schema":SCHEMA,"entry_steps":["a"],"steps":[step("c",["b"]),step("a",required=False),step("b",["a"],False)]}}

def run(obs):
    return validate("Assess evidence",obs,[],True)

class PlanGraphTests(unittest.TestCase):
    def test_deterministic_order_and_transitive_required_closure(self):
        r=run(fixture())
        self.assertEqual(r["order"],["a","b","c"])
        self.assertEqual(r["required_closure"],["a","b","c"])
        self.assertFalse(r["execution_allowed"])
    def test_cycle_rejected(self):
        o=fixture()
        o[FIELD]["steps"][0]["depends_on"]=["b"]
        o[FIELD]["steps"][2]["depends_on"]=["c"]
        with self.assertRaisesRegex(ValueError,"cyclic_plan_graph"):
            run(o)
    def test_orphan_dependency_rejected(self):
        o=fixture()
        o[FIELD]["steps"][0]["depends_on"]=["missing"]
        with self.assertRaisesRegex(ValueError,"missing_plan_prerequisite"):
            run(o)
    def test_unreachable_mandatory_branch_rejected(self):
        o=fixture()
        o[FIELD]["steps"].append(step("unreachable"))
        with self.assertRaisesRegex(ValueError,"unreachable_plan_step"):
            run(o)
    def test_all_predecessors_must_be_reachable(self):
        o=fixture()
        o[FIELD]["steps"]+=[step("unreachable",required=False)]
        o[FIELD]["steps"][0]["depends_on"].append("unreachable")
        with self.assertRaisesRegex(ValueError,"unreachable_plan_step"):
            run(o)
    def test_duplicate_and_self_dependency_rejected(self):
        for duplicate in (True,False):
            o=fixture()
            if duplicate: o[FIELD]["steps"].append(o[FIELD]["steps"][0])
            else: o[FIELD]["steps"][0]["depends_on"]=["c"]
            with self.assertRaises(ValueError):
                run(o)
    def test_missing_required_goal_coverage_rejected(self):
        from services.fabric.msc_goal_decomposition import SCHEMA as TREE_SCHEMA
        o=fixture()
        o["goal_decomposition"]={"schema":TREE_SCHEMA,"nodes":[{"id":"child","parent":"root","required":True,
            "outcome":"Assess storage","completion_checks":[{"fact":"storage","op":"eq","value":True}]}]}
        with self.assertRaisesRegex(ValueError,"required_goal_plan_step_missing"):
            run(o)
    def test_legacy_no_graph_and_no_execution(self):
        r=run({})
        self.assertFalse(r["declared"])
        self.assertFalse(r["execution_allowed"])
