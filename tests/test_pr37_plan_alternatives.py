import unittest
from services.fabric.msc_plan_alternatives import generate,MAX_VARIANTS
from services.fabric.msc_plan_graph import SCHEMA
from services.fabric.msc_goal_normalization import SCHEMA as GOAL_SCHEMA

def step(key,required,deps,cap=None):
    return {"id":key,"goal_ref":"root","required":required,"depends_on":deps,"capability_id":cap,
        "capability_revision":1 if cap else None,"cost_ref":key+"_cost","risk_ref":key+"_risk"}

def fixture():
    return {"goal_contract":{"schema":GOAL_SCHEMA,"outcome":"Assess evidence","scope":"legacy-shared",
        "effect":"read_only","permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
        "plan_graph":{"schema":SCHEMA,"entry_steps":["a"],"steps":[step("a",True,[]),step("b",False,["a"]),step("c",False,["b"])]},
        "ready":True,"a_cost":{"value":"0.1","unit":"USD"},"b_cost":{"value":"0.2","unit":"USD"},
        "c_cost":{"value":"0.3","unit":"USD"},"a_risk":"low","b_risk":"moderate","c_risk":"high"}

def run(obs,constraints=None,facts=None):
    return generate("Assess evidence",obs,constraints or [],True,obs if facts is None else facts)

class PlanAlternativesTests(unittest.TestCase):
    def test_dependency_closed_alternatives_exact_cost_and_risk(self):
        r=run(fixture())
        self.assertEqual([x["step_ids"] for x in r["alternatives"]],[["a"],["a","b"],["a","b","c"]])
        self.assertEqual([x["estimates"]["cost_exact"] for x in r["alternatives"]],["1/10","3/10","3/5"])
        self.assertEqual(r["alternatives"][-1]["estimates"]["maximum_reported_risk"],"high")
        self.assertEqual(len(r["comparisons"]),3)
        self.assertIsNone(r["automatic_winner"])
    def test_unknown_optional_capability_excluded_with_dependents(self):
        o=fixture()
        o["plan_graph"]["steps"][1].update(capability_id="invented.tool",capability_revision=1)
        r=run(o)
        self.assertEqual([x["step_ids"] for x in r["alternatives"]],[["a"]])
        self.assertTrue(all("unknown_capability" in x["reasons"] for x in r["excluded"]))
    def test_mandatory_capability_unverified_holds_all(self):
        for capability in ("world.state","world.observe","master.runs","unknown.tool"):
            o=fixture()
            o["plan_graph"]["steps"][0].update(capability_id=capability,capability_revision=1)
            r=run(o)
            self.assertTrue(r["review_hold"])
            self.assertEqual(r["alternatives"],[])
    def test_constraint_failure_excludes_every_variant(self):
        r=run(fixture(),['hard:{"fact":"ready","op":"eq","value":false}'])
        self.assertTrue(r["review_hold"])
        self.assertTrue(all("constraints_violated_or_unverified" in x["reasons"] for x in r["excluded"]))
    def test_unadmitted_or_changed_estimate_not_used(self):
        o=fixture()
        facts={**o,"a_cost":{"value":"0","unit":"USD"}}
        self.assertTrue(run(o,facts=facts)["review_hold"])
    def test_currency_mismatch_excluded(self):
        o=fixture()
        o["b_cost"]["unit"]="EUR"
        r=run(o)
        self.assertEqual(len(r["alternatives"]),1)
        self.assertTrue(all("incompatible_step_cost_currency" in x["reasons"] for x in r["excluded"]))
    def test_repeated_cost_reference_excluded(self):
        o=fixture()
        o["plan_graph"]["steps"][1]["cost_ref"]="a_cost"
        self.assertEqual(len(run(o)["alternatives"]),1)
    def test_no_execution_or_actual_feasibility_granted(self):
        r=run(fixture())
        self.assertFalse(r["actual_feasibility_verified"])
        self.assertFalse(r["execution_allowed"])
        self.assertTrue(all(not x["dispatch_allowed"] for x in r["alternatives"]))

    def test_non_chain_optional_combinations_are_considered(self):
        o=fixture()
        o["plan_graph"]["steps"][2]["depends_on"]=["a"]
        r=run(o)
        self.assertIn(["a","b","c"],[x["step_ids"] for x in r["alternatives"]])
        self.assertIn(["a","c"],[x["step_ids"] for x in r["alternatives"]])
        self.assertGreaterEqual(r["enumerated_selections"],4)
        self.assertTrue(r["enumeration_complete"])
    def test_frontier_never_approves_a_winner(self):
        r=run(fixture())
        self.assertEqual(r["frontier_ids"],[r["alternatives"][0]["alternative_id"]])
        self.assertIsNone(r["automatic_winner"])
        self.assertFalse(r["execution_allowed"])
    def test_empty_required_estimates_hold_not_crash(self):
        o=fixture()
        o["plan_graph"]["steps"][0]["cost_ref"]=None
        r=run(o)
        self.assertTrue(r["review_hold"])
        self.assertEqual(r["alternatives"],[])
    def test_candidate_budget_reproducible(self):
        o=fixture()
        o["plan_graph"]["steps"].extend(
            {**step("opt"+str(i),False,["a"]), "cost_ref":"a_cost","risk_ref":"a_risk"}
            for i in range(7))
        first=run(o)
        self.assertLessEqual(len(first["alternatives"]),MAX_VARIANTS)
        self.assertEqual(first,run(o))

    def test_conflicting_branch_audit_stays_bounded(self):
        o=fixture()
        for i in range(10):
            o["plan_graph"]["steps"].append(step("x"+str(i),False,["a"]))
        r=run(o)
        self.assertLessEqual(r["candidate_count"],MAX_VARIANTS)
        self.assertFalse(r["execution_allowed"])
