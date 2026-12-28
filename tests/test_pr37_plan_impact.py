import unittest
from copy import deepcopy
from services.fabric.msc_plan_impact import preview
from services.fabric.msc_plan_graph import SCHEMA
from services.fabric.msc_goal_normalization import SCHEMA as GOAL_SCHEMA

def fixture():
    def step(key,cap,deps,required):
        return {"id":key,"goal_ref":"root","required":required,"depends_on":deps,
                "capability_id":cap,"capability_revision":1 if cap else None,
                "cost_ref":key+"_cost","risk_ref":key+"_risk"}
    return {"goal_contract":{"schema":GOAL_SCHEMA,"outcome":"Assess evidence","scope":"legacy-shared",
        "effect":"read_only","permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
        "plan_graph":{"schema":SCHEMA,"entry_steps":["a"],"steps":[step("a","world.state",[],True),
        step("b","world.observe",["a"],False),step("c",None,["b"],False)]},
        "ready":True,"a_cost":{"value":"0.1","unit":"USD"},"b_cost":{"value":"0.2","unit":"USD"},
        "c_cost":{"value":"0.3","unit":"USD"},"a_risk":"low","b_risk":"moderate","c_risk":"high"}

def run(o,facts=None,constraints=None):
    return preview("Assess evidence",o,constraints or [],True,o if facts is None else facts)

class PlanImpactTests(unittest.TestCase):
    def test_effects_distinguished_not_verified(self):
        r=run(fixture())
        self.assertEqual([x["declared_effect"] for x in r["steps"]],["declared_read","potential_mutation","unknown"])
        self.assertTrue(all(x["affected_record_count"] is None for x in r["steps"]))
        self.assertFalse(r["actual_effect_verified"])
    def test_required_and_full_costs_exact(self):
        r=run(fixture())
        self.assertEqual([x["reported_estimate"]["cost_exact"] for x in r["variants"]],["1/10","3/5"])
        self.assertEqual(r["variants"][1]["potential_mutation_steps"],1)
    def test_no_mutation_deterministic(self):
        o=fixture()
        original=deepcopy(o)
        first=run(o)
        self.assertEqual(first,run(o))
        self.assertEqual(o,original)
        self.assertFalse(first["mutation_performed"])
        self.assertFalse(first["dispatch_performed"])
    def test_changed_estimate_and_duplicate_cost_ref_held(self):
        o=fixture()
        r=run(o,{**o,"a_cost":{"value":"0","unit":"USD"}})
        self.assertIsNone(r["steps"][0]["reported_estimate"])
        o["plan_graph"]["steps"][1]["cost_ref"]="a_cost"
        r=run(o)
        self.assertIsNone(r["variants"][1]["reported_estimate"])
        self.assertIn("repeated_cost_reference",r["variants"][1]["blockers"])
    def test_unknown_and_revision_mismatch_never_report_as_wired(self):
        for cap,rev in (("unknown.tool",1),("world.state",2),("master.runs",1)):
            o=fixture()
            o["plan_graph"]["steps"][0].update(capability_id=cap,capability_revision=rev)
            self.assertEqual(run(o)["steps"][0]["declared_effect"],"unknown")
    def test_constraints_and_scope_unknown_hold(self):
        r=run(fixture(),constraints=['hard:{"fact":"ready","op":"eq","value":false}'])
        self.assertTrue(r["review_hold"])
        self.assertIn("constraints_violated_or_unverified",r["variants"][0]["blockers"])
    def test_no_plan_has_no_preview_hold(self):
        r=run({})
        self.assertFalse(r["review_hold"])
        self.assertEqual(r["steps"],[])
        self.assertFalse(r["execution_allowed"])

    def test_delta_separates_optional_mutations_and_store_footprint(self):
        r=run(fixture())
        delta=r["optional_impact_delta"]
        self.assertEqual(delta["additional_step_ids"],["b","c"])
        self.assertEqual(delta["additional_potential_mutation_steps"],["b"])
        self.assertFalse(delta["actual_effect_verified"])
        self.assertIn("world-model.sqlite3",r["variants"][1]["referenced_prerequisite_stores"])
    def test_reported_resource_envelope_is_never_host_capacity(self):
        from services.fabric.msc_plan_resources import SCHEMA as RSCHEMA
        o=fixture()
        dimensions=("cpu_ms","disk_bytes","elapsed_ms","effect_count")
        o["plan_resources"]={"schema":RSCHEMA,"limits":{k:1 for k in dimensions},
            "steps":[{"step_id":"a","demand":{k:2 for k in dimensions}}]}
        r=run(o)
        self.assertTrue(r["steps"][0]["reported_resource_envelope"]["review_hold"])
        self.assertIn("reported_variant_resource_envelope_held",r["variants"][0]["blockers"])
        self.assertFalse(r["actual_effect_verified"])
    def test_catalog_risk_floor_never_truth(self):
        r=run(fixture())
        self.assertEqual([x["minimum_catalog_risk_tier"] for x in r["steps"]],["moderate","high","unknown"])
        self.assertTrue(all(not x["affected_scope_verified"] for x in r["steps"]))
