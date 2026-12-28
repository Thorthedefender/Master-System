import unittest
from services.fabric.msc_plan_feasibility import assess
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

def run(obs, facts=None, scoped=True):
    return assess("Assess evidence", obs, [], scoped, obs if facts is None else facts)

class PlanFeasibilityTests(unittest.TestCase):
    def test_unbound_mandatory_step_holds(self):
        r = run(fixture())
        self.assertEqual(r["mandatory_held_steps"], ["a"])
        self.assertTrue(r["review_hold"])
        self.assertFalse(r["activation_allowed"])
    def test_catalog_match_not_grant(self):
        o = fixture()
        o["plan_graph"]["steps"][0].update(capability_id="world.state", capability_revision=1)
        row = run(o)["steps"][0]
        self.assertTrue(row["catalog_descriptor_matched"])
        self.assertIn("authenticated_step_grant_missing", row["blockers"])
        self.assertFalse(row["dispatch_allowed"])
    def test_unknown_and_retired_and_wrong_revision(self):
        for cap, rev, reason in (("invented.tool",1,"unknown_capability"),("master.runs",1,"retired_capability"),("world.state",2,"capability_revision_mismatch")):
            o = fixture()
            o["plan_graph"]["steps"][0].update(capability_id=cap, capability_revision=rev)
            self.assertIn(reason, run(o)["steps"][0]["blockers"])
    def test_missing_or_changed_estimate(self):
        o = fixture()
        facts = {**o, "a_cost": {"value":"0","unit":"USD"}}
        self.assertIn("missing_or_changed_cost_ref", run(o, facts)["steps"][0]["blockers"])
    def test_dependency_and_scope_holds(self):
        r = run(fixture(), scoped=False)
        self.assertEqual(r["steps"][1]["held_prerequisites"], ["a"])
        self.assertIn("scope_not_admitted", r["steps"][0]["blockers"])
    def test_no_graph_does_not_create_hold(self):
        r = run({})
        self.assertFalse(r["review_hold"])
        self.assertFalse(r["actual_feasibility_verified"])
    def test_forged_caller_capacity_and_grant_do_not_authorize(self):
        o = {**fixture(), "capacity_verified":True, "grant_verified":True}
        self.assertTrue(run(o)["review_hold"])
        self.assertFalse(run(o)["steps"][0]["capacity_verified"])

    def test_structured_hard_constraint_failure_is_blocker(self):
        o=fixture()
        r=assess("Assess evidence",o,['hard:{"fact":"ready","op":"eq","value":false}'],True,o)
        self.assertTrue(r["reported_constraint_checks"]["review_hold"])
        self.assertIn("constraints_violated_or_unverified",r["steps"][0]["blockers"])
    def test_malformed_cost_cannot_pass_declared_input_contract(self):
        o=fixture()
        o["a_cost"]={"value":"not-a-number","unit":"USD"}
        r=run(o)
        self.assertFalse(r["steps"][0]["declared_inputs_bounded"])
        self.assertTrue(any(x.startswith("invalid_or_missing_step_estimate:") for x in r["steps"][0]["blockers"]))
    def test_reported_overcapacity_is_held_not_real_capacity(self):
        from services.fabric.msc_plan_resources import SCHEMA as RESOURCE_SCHEMA
        o=fixture()
        keys=("cpu_ms","disk_bytes","elapsed_ms","effect_count")
        o["plan_resources"]={"schema":RESOURCE_SCHEMA,"limits":{k:1 for k in keys},
            "steps":[{"step_id":"a","demand":{k:2 for k in keys}}]}
        r=run(o)
        self.assertTrue(r["mandatory_reported_resources"]["review_hold"])
        self.assertIn("reported_resource_envelope_missing_or_exceeded",r["steps"][0]["blockers"])
        self.assertFalse(r["steps"][0]["capacity_verified"])
        self.assertFalse(r["activation_allowed"])
