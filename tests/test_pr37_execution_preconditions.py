import unittest
from unittest.mock import patch
from types import SimpleNamespace
from services.fabric.msc_execution_preconditions import assess,core_health
from services.fabric.msc_plan_revision import snapshot
from services.fabric.msc_context_manifest import ContextHold

def cycle():
    c={"cycle_id":"cycle","runtime_context":{"run_id":"run","project":"legacy-shared","principal":"unattributed-local","policy_revision":"v1"},
       "goal":"Review","observations":{},"constraints":[],"context_manifest":{"scope_admission_checked":True},
       "candidate_plan":["review"],"evidence":{"plan_graph":{"declared":False,"steps":[]},"plan_feasibility":{},
       "plan_alternatives":{},"missing_information":{"prerequisites_unresolved":True},"abstention":{"candidate_review_permitted":False}}}
    c["evidence"]["plan_revision"]=snapshot(c)
    return c

class PreconditionsTests(unittest.TestCase):
    def run_check(self,c=None,superseded=False,source_error=None,healthy=True):
        c=c or cycle()
        pin=c["evidence"]["plan_revision"]["revision_sha256"]
        review={"cycle_id":c["cycle_id"],"revision_sha256":pin,"operator_review_attested":True,"execution_approval":False}
        with patch("services.fabric.msc_execution_preconditions.core_health",return_value={"brain":healthy}),patch("services.fabric.msc_execution_preconditions.verify_current_cycle",side_effect=source_error):
            return assess(SimpleNamespace(),c,pin,review,superseded=superseded)
    def test_review_grant_never_dispatch_grant(self):
        r=self.run_check()
        self.assertIn("execution_grant_missing",r["blockers"])
        self.assertFalse(r["execution_allowed"])
        self.assertFalse(r["dispatch_performed"])
    def test_changed_dependency_holds(self):
        r=self.run_check(source_error=ContextHold(["retained_world_revision_changed"]))
        self.assertIn("retained_source_revalidation_failed",r["blockers"])
        self.assertFalse(r["retained_sources_current_at_check"])
    def test_superseded_revision_held(self):
        self.assertIn("revision_superseded_or_unknown",self.run_check(superseded=True)["blockers"])
    def test_unavailable_store_held(self):
        self.assertIn("core_store_probe_failed",self.run_check(healthy=False)["blockers"])
    def test_missing_inventory_held(self):
        self.assertIn("affected_set_not_verified",self.run_check()["blockers"])
    def test_modified_candidate_rejected(self):
        c=cycle();c["candidate_plan"].append("different")
        with self.assertRaises(ValueError):self.run_check(c)
    def test_no_store_path_not_created(self):
        self.assertFalse(any(core_health(SimpleNamespace()).values()))

    def test_transaction_fence_rejects_missing_transaction(self):
        import sqlite3
        from services.fabric.msc_execution_preconditions import check_same_store_fence
        c=cycle()
        with sqlite3.connect(":memory:") as con:
            review={"cycle_id":"cycle","revision_sha256":c["evidence"]["plan_revision"]["revision_sha256"],
                "execution_approval":False,"receipt_sha256":"review"}
            with self.assertRaises(RuntimeError):
                check_same_store_fence(con,SimpleNamespace(),c,review,__import__("datetime").datetime.now(__import__("datetime").timezone.utc))
    def test_fence_rejects_mutated_original_before_any_executor(self):
        import sqlite3,json
        from datetime import datetime,timezone
        from services.fabric.msc_execution_preconditions import check_same_store_fence
        c=cycle()
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY,result_json TEXT)")
            con.execute("INSERT INTO cognitive_cycles VALUES(?,?)",(c["cycle_id"],json.dumps(c)))
            con.commit()
            con.execute("BEGIN IMMEDIATE")
            candidate={**c,"goal":"mutated"}
            review={"cycle_id":"cycle","revision_sha256":c["evidence"]["plan_revision"]["revision_sha256"],"execution_approval":False}
            with self.assertRaises(ValueError):
                check_same_store_fence(con,SimpleNamespace(),candidate,review,datetime.now(timezone.utc))

    def test_final_source_recheck_after_health_probe_fails_closed(self):
        import sqlite3,json
        from contextlib import ExitStack
        from datetime import datetime,timezone
        from services.fabric.msc_execution_preconditions import check_same_store_fence
        c=cycle()
        review={"cycle_id":"cycle","revision_sha256":c["evidence"]["plan_revision"]["revision_sha256"],
            "operator_review_attested":True,"execution_approval":False,"receipt_sha256":"review"}
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY,result_json TEXT)")
            con.execute("CREATE TABLE cognitive_plan_supersessions(previous_cycle_id TEXT)")
            con.execute("INSERT INTO cognitive_cycles VALUES(?,?)",("cycle",json.dumps(c)))
            with ExitStack() as stack:
                for name in ("msc_plan_approval.store_or_check","msc_plan_cancellation.require_active",
                    "msc_plan_pause.require_unpaused","msc_decision_corrections.require_not_corrected",
                    "msc_decision_rejections.require_not_rejected","msc_decision_validity.require_current"):
                    stack.enter_context(patch("services.fabric."+name))
                stack.enter_context(patch("services.fabric.msc_plan_revision.verify_registered",return_value=c["evidence"]["plan_revision"]))
                stack.enter_context(patch("services.fabric.msc_decision_scope.recheck_live",return_value={"snapshot_matched":True}))
                stack.enter_context(patch("services.fabric.msc_execution_preconditions.core_health",return_value={"brain":True}))
                stack.enter_context(patch("services.fabric.msc_execution_preconditions.verify_current_cycle",
                    side_effect=[None,None,ContextHold(["retained_world_revision_changed"])]))
                with self.assertRaises(ContextHold):
                    check_same_store_fence(con,SimpleNamespace(),c,review,datetime.now(timezone.utc))

    def test_actual_core_schemas_not_unrelated_sqlite_files(self):
        import tempfile,sqlite3
        from pathlib import Path
        from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
        from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
        from services.fabric.msc_logic_rules import LogicRuleStore
        from services.fabric.msc_memory_fabric import MemoryFabricStore
        from services.fabric.msc_world_model import WorldModelStore
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            fabric=ExpandedCognitiveFabricStore(root/"fabric.db")
            memory=MemoryFabricStore(root/"memory.db",fabric)
            logic=LogicRuleStore(root/"logic.db")
            world=WorldModelStore(root/"world.db",fabric,memory)
            engine=CognitiveCycleEngine(root/"brain.db",fabric,logic,memory,world)
            self.assertTrue(all(core_health(engine).values()),core_health(engine))
            with sqlite3.connect(root/"wrong.db") as con:
                con.execute("CREATE TABLE unrelated(id INTEGER)")
            engine.world=SimpleNamespace(db_path=root/"wrong.db")
            self.assertFalse(core_health(engine)["world_model"])
