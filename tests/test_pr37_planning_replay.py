import unittest
from unittest.mock import patch
from services.fabric.msc_planning_replay import evaluate,stage_digests,semantic_digests,permute_graph,capture,verify_cycle_planning_replay
from services.fabric.msc_plan_graph import SCHEMA
from services.fabric.msc_goal_normalization import SCHEMA as GOAL
def fixture():
    def step(k,required,deps):
        return {"id":k,"goal_ref":"root","required":required,"depends_on":deps,"capability_id":None,
            "capability_revision":None,"cost_ref":k+"_cost","risk_ref":k+"_risk"}
    o={"goal_contract":{"schema":GOAL,"outcome":"Assess evidence","scope":"legacy-shared","effect":"read_only",
        "permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
        "plan_graph":{"schema":SCHEMA,"entry_steps":["a","b"],"steps":[step("a",False,[]),step("b",False,[]),step("c",True,["a","b"])]},
        "ready":True}
    for key in ("a","b","c"):
        o[key+"_cost"]={"value":"1","unit":"USD"};o[key+"_risk"]="low"
    return o
class ReplayTests(unittest.TestCase):
    def run_plan(self,o):return evaluate("Assess evidence",o,[],True,o)
    def test_same_input_reproduces_all_stages(self):
        o=fixture();self.assertEqual(stage_digests(self.run_plan(o)),stage_digests(self.run_plan(o)))
    def test_graph_permutation_preserves_policy(self):
        o=fixture();p=permute_graph(o)
        self.assertNotEqual(o["plan_graph"],p["plan_graph"])
        # The admitted facts exclude graph metadata.
        facts={k:v for k,v in o.items() if k!="plan_graph"}
        a=evaluate("Assess evidence",o,[],True,facts)
        b=evaluate("Assess evidence",p,[],True,facts)
        self.assertEqual(semantic_digests(a),semantic_digests(b))
    def test_changed_dependency_changes_graph(self):
        o=fixture();a=self.run_plan(o);o["plan_graph"]["steps"][2]["depends_on"]=["a"]
        self.assertNotEqual(a["plan_graph"]["graph_sha256"],self.run_plan(o)["plan_graph"]["graph_sha256"])
    def cycle(self):
        o=fixture();facts={k:v for k,v in o.items() if k!="plan_graph"}
        c={"goal":"Assess evidence","observations":o,"constraints":[],"context_manifest":{"scope_admission_checked":True},
            "logic":{},"contradiction_graph":{},"evidence":evaluate("Assess evidence",o,[],True,facts)}
        return c,facts
    def test_changed_environment_rejected_before_replay(self):
        c,f=self.cycle();c["evidence"]["planning_replay"]={"environment":{"version":1}}
        with patch("services.fabric.msc_planning_replay.environment",return_value={"version":2}):
            with self.assertRaisesRegex(ValueError,"environment_changed"):verify_cycle_planning_replay(c)
    def test_pinned_capture_and_recompute(self):
        c,f=self.cycle()
        with patch("services.fabric.msc_planning_replay.environment",return_value={"version":1}),patch("services.fabric.msc_planning_replay.constraint_policy.projection",return_value=f):
            c["evidence"]["planning_replay"]=capture(c)
            self.assertEqual(verify_cycle_planning_replay(c),c["evidence"]["planning_replay"])
            self.assertFalse(c["evidence"]["planning_replay"]["execution_allowed"])
    def test_tampered_stage_rejected(self):
        c,f=self.cycle();c["evidence"]["plan_graph"]["order"].reverse()
        with patch("services.fabric.msc_planning_replay.environment",return_value={"version":1}),patch("services.fabric.msc_planning_replay.constraint_policy.projection",return_value=f):
            with self.assertRaisesRegex(ValueError,"nondeterminism"):capture(c)
    def test_absent_graph_preserves_empty_policy(self):
        self.assertFalse(evaluate("Assess evidence",{},[],True,{})["plan_graph"]["declared"])
