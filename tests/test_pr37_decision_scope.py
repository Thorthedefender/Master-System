import unittest
from services.fabric.msc_decision_scope import assess,recheck_snapshot,SCHEMA
from services.fabric.msc_goal_normalization import SCHEMA as GOAL
from services.fabric.msc_plan_graph import SCHEMA as GRAPH

def fixture():
    o={"goal_contract":{"schema":GOAL,"outcome":"Review inventory","scope":"legacy-shared","effect":"read_only","permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
       "plan_graph":{"schema":GRAPH,"entry_steps":["a"],"steps":[{"id":"a","goal_ref":"root","required":True,"depends_on":[],"capability_id":None,"capability_revision":None,"cost_ref":None,"risk_ref":None}]},
       "plan_targets":{"schema":SCHEMA,"maximum_records":1,"steps":[{"step_id":"a","entity_ids":["one"]}]}}
    world={"snapshot":{"revision":1},"relevant_entities":[{"entity_id":"one","name":"inventory","tags":[],"freshness":{"current_evidence_eligible":True}}]}
    return o,world
def run(o,w,scope=True):return assess("Review inventory",o,[],scope,w)
class ScopeTests(unittest.TestCase):
    def test_exact_retained_match_not_actual_effect(self):
        o,w=fixture();r=run(o,w)
        self.assertEqual(r["steps"][0]["matched_retained_count"],1)
        self.assertIsNone(r["steps"][0]["actual_affected_record_count"])
        self.assertTrue(r["review_hold"])
    def test_cap_exceeded(self):
        o,w=fixture();o["plan_targets"]["steps"][0]["entity_ids"].append("two")
        self.assertIn("declared_record_cap_exceeded",run(o,w)["blockers"])
    def test_unbounded_missing(self):
        o,w=fixture();del o["plan_targets"]
        self.assertIn("unbounded_or_missing_step_targets",run(o,w)["blockers"])
    def test_private_record_and_unadmitted_scope(self):
        o,w=fixture();self.assertEqual(run(o,w,False)["steps"][0]["matched_retained_count"],0)
        w["relevant_entities"][0]["project_id"]="private"
        self.assertEqual(run(o,w)["steps"][0]["matched_retained_count"],0)
    def test_snapshot_insert_invalidates(self):
        o,w=fixture();r=run(o,w)
        self.assertTrue(recheck_snapshot(r,w,"Review inventory")["snapshot_matched"])
        w["snapshot"]["revision"]=2
        with self.assertRaises(ValueError):recheck_snapshot(r,w,"Review inventory")
    def test_same_revision_changed_projection_invalidates(self):
        o,w=fixture();r=run(o,w);w["relevant_entities"][0]["state"]={"count":2}
        with self.assertRaises(ValueError):recheck_snapshot(r,w,"Review inventory")
    def test_wildcard_and_duplicate_rejected(self):
        for ids in (["*"],["one","one"]):
            o,w=fixture();o["plan_targets"]["steps"][0]["entity_ids"]=ids
            with self.assertRaises(ValueError):run(o,w)

    def test_same_revision_freshness_change_invalidates_target_view(self):
        o,w=fixture();receipt=run(o,w)
        w["relevant_entities"][0]["freshness"]["current_evidence_eligible"]=False
        with self.assertRaises(ValueError):recheck_snapshot(receipt,w,"Review inventory")
    def test_native_live_recheck_denies_changed_target_without_dispatch(self):
        from types import SimpleNamespace
        from services.fabric.msc_decision_scope import recheck_live
        o,w=fixture();receipt=run(o,w)
        cycle={"goal":"Review inventory","observations":o,"constraints":[],
               "context_manifest":{"scope_admission_checked":True},"world_context":w,
               "evidence":{"decision_scope":receipt}}
        engine=SimpleNamespace(world=object(),_world_context=lambda goal,obs:w)
        self.assertTrue(recheck_live(engine,cycle)["live_sample_rechecked"])
        self.assertFalse(recheck_live(engine,cycle)["execution_allowed"])
        engine._world_context=lambda goal,obs:{**w,"snapshot":{"revision":2}}
        with self.assertRaises(ValueError):recheck_live(engine,cycle)
    def test_global_inventory_window_remains_unverified(self):
        o,w=fixture();w["summary"]={"entities":11}
        result=run(o,w)
        self.assertIn("native_target_inventory_window_incomplete",result["blockers"])
        self.assertFalse(result["complete_inventory_verified"])

    def test_exact_admitted_native_target_read_with_real_store(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from services.fabric.msc_world_model import WorldModelStore
        from services.fabric.msc_decision_scope import native_target_recheck
        with tempfile.TemporaryDirectory() as folder:
            world=WorldModelStore(Path(folder)/"world.sqlite3")
            world.observe(kind="sensor",name="Review inventory",state={"ready":True},entity_id="one")
            world.observe(kind="sensor",name="Unrelated private fixture",state={},entity_id="two")
            full=world.state(limit=10)
            o,_=fixture()
            w={"snapshot":full["snapshot"],"relevant_entities":[e for e in full["entities"] if e["entity_id"]=="one"]}
            receipt=run(o,w)
            result=native_target_recheck(SimpleNamespace(world=world),{"goal":"Review inventory","observations":o,"constraints":[],"context_manifest":{"scope_admission_checked":True}},receipt,w)
            self.assertTrue(result["native_target_rows_rechecked"])
            self.assertEqual(result["matched_native_target_count"],1)
            self.assertTrue(result["all_declared_targets_matched"])
            world.observe(kind="sensor",name="Review inventory",state={"ready":False},entity_id="one")
            with self.assertRaisesRegex(ValueError,"revision_changed"):
                native_target_recheck(SimpleNamespace(world=world),{"goal":"Review inventory","observations":o,"constraints":[],"context_manifest":{"scope_admission_checked":True}},receipt,w)
