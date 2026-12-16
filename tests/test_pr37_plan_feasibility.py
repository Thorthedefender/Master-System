import unittest
from services.fabric.msc_plan_feasibility import assess
from tests.test_pr37_plan_alternatives import fixture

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
