import unittest
from unittest.mock import patch
from services.fabric.msc_planning_horizon import limits,measures,assess,expansion,HARD_LIMITS,SCHEMA

def graph():
    return {"declared":True,"graph_sha256":"g","order":["a","b","c"],
            "steps":[{"id":"a","depends_on":[]},{"id":"b","depends_on":["a"]},{"id":"c","depends_on":["b"]}]}
class HorizonTests(unittest.TestCase):
    def test_depth_edges_and_serial_elapsed(self):
        g=graph();nodes={"x":{"parent":"root"},"y":{"parent":"x"}}
        r=measures(g,nodes,({}, {k:{"elapsed_ms":10} for k in g["order"]}))
        self.assertEqual(r,{"max_goal_depth":2,"max_goal_nodes":2,"max_steps":3,
            "max_dependency_depth":3,"max_edges":2,"max_elapsed_ms":30})
    def test_missing_duration_unknown(self):
        self.assertIsNone(measures(graph(),{},None)["max_elapsed_ms"])
    def test_no_limit_extension_or_bool(self):
        for n in (33,0,True,1.5):
            with self.assertRaises(ValueError):
                limits({"planning_horizon":{"schema":SCHEMA,**HARD_LIMITS,"max_steps":n}},graph())
    def test_tighter_limit_accepted(self):
        self.assertEqual(limits({"planning_horizon":{"schema":SCHEMA,**HARD_LIMITS,"max_steps":2}},graph())["max_steps"],2)
    def test_exceeded_budget_does_not_truncate_mandatory_steps(self):
        o={"planning_horizon":{"schema":SCHEMA,**HARD_LIMITS,"max_steps":2}}
        with patch("services.fabric.msc_planning_horizon.validate",return_value=graph()),patch("services.fabric.msc_planning_horizon.normalize_tree",return_value=None):
            r=assess("Review",o,[],True)
        self.assertTrue(r["review_hold"])
        self.assertIn("max_steps",r["exceeded_dimensions"])
        self.assertFalse(r["mandatory_steps_truncated"])
        self.assertFalse(r["recursive_expansion_performed"])
    def test_zero_duration_unknown(self):
        g=graph();self.assertIsNone(measures(g,{},({}, {k:{"elapsed_ms":0} for k in g["order"]}))["max_elapsed_ms"])
    def test_expansion_requires_fresh_review(self):
        a={"declared":True,"graph_sha256":"a","goal_tree_sha256":"t","constraints_sha256":"c",
            "limits":dict(HARD_LIMITS),"measures":dict(HARD_LIMITS),"horizon_sha256":"a","review_hold":False}
        b={**a,"graph_sha256":"b","horizon_sha256":"b"}
        old={"cycle_id":"old","revision_sha256":"old","scope_admitted":True,"scope_sha256":"s","objective_sha256":"o"}
        new={**old,"cycle_id":"new","revision_sha256":"new"}
        with patch("services.fabric.msc_planning_horizon.verify_cycle_horizon",side_effect=[a,b]),patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",side_effect=[old,new]):
            r=expansion({}, {})
        self.assertTrue(r["fresh_review_required"])
        self.assertFalse(r["automatic_continuation_allowed"])
    def test_cycle_or_missing_goal_parent_denied(self):
        for nodes in ({'x':{'parent':'x'}},{'x':{'parent':'missing'}}):
            with self.assertRaises(ValueError):measures(graph(),nodes,None)
    def test_tightened_or_unknown_budget_requires_fresh_review(self):
        a={'declared':True,'graph_sha256':'g','goal_tree_sha256':'t','constraints_sha256':'c','limits':dict(HARD_LIMITS),'measures':dict(HARD_LIMITS),'horizon_sha256':'a','review_hold':False}
        old={'cycle_id':'old','revision_sha256':'old','scope_admitted':True,'scope_sha256':'s','objective_sha256':'o'}
        new={**old,'cycle_id':'new','revision_sha256':'new'}
        for b in ({**a,'limits':{**a['limits'],'max_steps':1}},{**a,'measures':{**a['measures'],'max_elapsed_ms':None}}):
            with patch('services.fabric.msc_planning_horizon.verify_cycle_horizon',side_effect=[a,b]),patch('services.fabric.msc_plan_revision.verify_cycle_plan_revision',side_effect=[old,new]):
                self.assertTrue(expansion({}, {})['fresh_review_required'])
    def test_scope_change_rejected(self):
        a={"declared":True};old={"cycle_id":"a","scope_admitted":True,"scope_sha256":"s","objective_sha256":"o"}
        with patch("services.fabric.msc_planning_horizon.verify_cycle_horizon",side_effect=[a,a]),patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",side_effect=[old,{**old,"cycle_id":"b","scope_sha256":"other"}]):
            with self.assertRaises(PermissionError):expansion({}, {})

    def test_actual_review_elapsed_budget_is_distinct_from_execution_runtime(self):
        from services.fabric.msc_planning_horizon import live_budget
        receipt={"declared":True,"horizon_sha256":"h","limits":{"max_elapsed_ms":10},"review_hold":False}
        with patch("services.fabric.msc_planning_horizon.verify_cycle_horizon",return_value=receipt):
            self.assertFalse(live_budget({"cycle_id":"c"},10000000)["review_hold"])
            result=live_budget({"cycle_id":"c"},10000001)
            self.assertTrue(result["review_elapsed_limit_exceeded"])
            self.assertTrue(result["review_hold"])
            self.assertFalse(result["actual_execution_runtime_verified"])

    def test_cooperative_budget_stops_next_phase_and_rejects_regression(self):
        from services.fabric.msc_planning_horizon import ReviewBudget
        receipt={"declared":True,"horizon_sha256":"h","limits":{"max_elapsed_ms":10},"review_hold":False}
        with patch("services.fabric.msc_planning_horizon.verify_cycle_horizon",return_value=receipt):
            clock=iter([10000000,10000001])
            budget=ReviewBudget({"cycle_id":"c"},0,clock=lambda:next(clock))
            budget.check("first")
            with self.assertRaisesRegex(PermissionError,"horizon_exhausted"):budget.check("next")
            clock=iter([100,99])
            budget=ReviewBudget({"cycle_id":"c"},0,clock=lambda:next(clock))
            budget.check("first")
            with self.assertRaisesRegex(ValueError,"clock_regressed"):budget.check("next")

    def test_real_expired_budget_stops_sql_snapshot_before_connect(self):
        import tempfile,time
        from pathlib import Path
        from types import SimpleNamespace
        from services.fabric.msc_world_model import WorldModelStore
        from services.fabric.msc_live_plan_feasibility import probe_world
        from services.fabric.msc_live_plan_impact import snapshot
        with tempfile.TemporaryDirectory() as folder:
            world=WorldModelStore(Path(folder)/"world.sqlite3")
            engine=SimpleNamespace(world=world)
            with self.assertRaisesRegex(ValueError,"review_budget_exhausted"):
                probe_world(engine,{"limit":1},review_deadline=time.monotonic()-1)
            with self.assertRaisesRegex(ValueError,"review_budget_exhausted"):
                with snapshot(engine,time.monotonic()-1):
                    self.fail("over-budget snapshot opened")
