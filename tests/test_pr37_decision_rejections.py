import json
import sqlite3
from services.fabric.msc_goal_normalization import digest
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from services.fabric.msc_decision_rejections import DDL,identity,record,require_not_rejected,require_candidate_admission
from services.fabric.msc_decision_outcome_journal import DDL as JOURNAL_DDL,read as outcome_history

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def fixture(key,projection="old",graph="graph"):
    r={"declared":True,"scope_admitted":True,"scope_sha256":"scope","objective_sha256":"goal","graph_sha256":graph,"revision_sha256":key}
    c={"cycle_id":key,"evidence":{"plan_revision":r,"decision_outcome":{"receipt_sha256":digest("outcome")},"source_dependencies":{"dependencies":[{"lane":"world","reference":"id","projection_sha256":projection}],"rule_revision":"rule","world_revision":1}}}
    review={"cycle_id":key,"revision_sha256":key,"operator_review_attested":True,"execution_approval":False,"receipt_sha256":"review"}
    return c,review

class RejectionTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY,result_json TEXT)")
        self.con.execute("CREATE TABLE cognitive_deferred_decisions(cycle_id TEXT,status TEXT,wake_json TEXT)")
        self.con.executescript(DDL)
        self.con.execute(JOURNAL_DDL)
        self.con.execute("INSERT INTO cognitive_deferred_decisions VALUES('a','waiting',NULL)")
        for name,key in (("verify_cycle_plan_revision","plan_revision"),("verify_cycle_outcome","decision_outcome")):
            p=patch("services.fabric.msc_decision_rejections."+name,side_effect=lambda c,k=key:c["evidence"][k])
            p.start();self.addCleanup(p.stop)
        p=patch("services.fabric.msc_decision_outcome_journal.verify_cycle_outcome",side_effect=lambda c:{"outcome":"deferred",**c["evidence"]["decision_outcome"]})
        p.start();self.addCleanup(p.stop)
        self.c,self.review=fixture("a")
        self.con.execute("INSERT INTO cognitive_cycles VALUES(?,?)",("a",json.dumps(self.c)))
        p=patch("services.fabric.msc_plan_revision.verify_registered",side_effect=lambda con,c:c["evidence"]["plan_revision"])
        p.start();self.addCleanup(p.stop)
    def reject(self):
        return record(self.con,self.c,self.review,"insufficient_evidence",NOW)
    def test_same_graph_and_native_evidence_denied_across_new_cycle(self):
        self.reject()
        c,_=fixture("b")
        with self.assertRaises(PermissionError):require_not_rejected(self.con,c)
    def test_global_world_revision_alone_not_change(self):
        self.reject();c,_=fixture("b");c["evidence"]["source_dependencies"]["world_revision"]=99
        with self.assertRaises(PermissionError):require_not_rejected(self.con,c)
    def test_changed_projection_permits_new_review_only(self):
        self.reject();c,_=fixture("b","new")
        require_not_rejected(self.con,c)
    def test_changed_graph_distinct_proposal(self):
        self.reject();c,_=fixture("b",graph="other")
        require_not_rejected(self.con,c)
    def test_idempotence_and_queue_invalidation(self):
        r=self.reject();self.assertEqual(self.reject(),r)
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions").fetchone()[0],"superseded")
        self.assertFalse(r["execution_allowed"])
    def test_linked_wakes_invalidated_on_record_and_replay(self):
        self.con.execute("INSERT INTO cognitive_deferred_decisions VALUES(?,?,?)",('parent','review_requested',json.dumps({'new_cycle_id':'a'})))
        self.reject()
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id='parent'").fetchone()[0],'superseded')
        self.con.execute("UPDATE cognitive_deferred_decisions SET status='review_requested' WHERE cycle_id='parent'")
        self.reject()
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id='parent'").fetchone()[0],'superseded')
    def test_resealed_wrong_cycle_denied(self):
        r=self.reject();r['cycle_id']='other';r['rejection_sha256']=digest({k:v for k,v in r.items() if k!='rejection_sha256'})
        self.con.execute('UPDATE cognitive_decision_rejections SET rejection_sha256=?,receipt_json=?',(r['rejection_sha256'],json.dumps(r)))
        with self.assertRaises(ValueError):require_not_rejected(self.con,self.c)
    def test_rejection_not_rewritten(self):
        self.reject()
        with self.assertRaises(PermissionError):record(self.con,self.c,self.review,"incorrect_plan",NOW)
    def test_corrupt_receipt_fails_closed(self):
        self.reject();self.con.execute("UPDATE cognitive_decision_rejections SET receipt_json='{}'")
        with self.assertRaises(ValueError):require_not_rejected(self.con,self.c)

    def test_native_denial_journal_is_idempotent(self):
        r=self.reject()
        report=outcome_history(self.con,"a",self.c)
        self.assertEqual([v["outcome"] for v in report["events"]],["deferred","denied"])
        self.assertFalse(report["external_execution_verified"])
        self.assertEqual(self.reject(),r)
        self.assertEqual(len(outcome_history(self.con,"a",self.c)["events"]),2)
    def test_lost_native_journal_denial_denied(self):
        self.reject()
        self.con.execute("DELETE FROM cognitive_decision_outcome_journal WHERE event_no=0")
        with self.assertRaises(ValueError):
            outcome_history(self.con,"a",self.c)

    def test_deleted_denial_event_cannot_restore_proposed_state(self):
        self.reject()
        self.con.execute("DELETE FROM cognitive_decision_outcome_journal WHERE event_no=1")
        with self.assertRaises(ValueError):
            outcome_history(self.con,"a",self.c)

    def test_rejection_and_outcome_rollback_together_on_journal_failure(self):
        self.con.execute("CREATE TRIGGER fail_denial BEFORE INSERT ON cognitive_decision_outcome_journal WHEN NEW.event_no=1 BEGIN SELECT RAISE(ABORT,'failed'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.reject()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_decision_rejections").fetchone()[0],0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_decision_outcome_journal").fetchone()[0],0)
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id='a'").fetchone()[0],"waiting")

    def test_renamed_unique_graph_steps_do_not_bypass_rejection(self):
        def graph(a,b):
            return {"declared":True,"entry_steps":[a],"steps":[
                {"id":a,"capability_id":"world.state","depends_on":[]},
                {"id":b,"capability_id":"world.observe","depends_on":[a]}]}
        self.c["evidence"]["plan_graph"]=graph("a","b")
        self.con.execute("UPDATE cognitive_cycles SET result_json=? WHERE cycle_id=?", (json.dumps(self.c),"a"))
        self.reject()
        new,_=fixture("b",graph="renamed")
        new["evidence"]["plan_graph"]=graph("x","y")
        with patch("services.fabric.msc_plan_revision.verify_registered",side_effect=lambda con,c:c["evidence"]["plan_revision"]):
            with self.assertRaises(PermissionError):require_not_rejected(self.con,new)
            new["evidence"]["plan_graph"]["steps"][1]["depends_on"]=[]
            require_not_rejected(self.con,new)

    def test_publication_gate_requires_snapshot_and_denies_new_cycle(self):
        self.reject()
        new,_=fixture("b")
        with self.assertRaisesRegex(PermissionError,"decision_rejected_unchanged_native_evidence"):
            require_candidate_admission(self.con,new)
        changed,_=fixture("b","new")
        require_candidate_admission(self.con,changed)
        self.con.commit()
        with self.assertRaises(RuntimeError):require_candidate_admission(self.con,changed)

    def test_undeclared_and_unscoped_diagnostics_not_review_admission(self):
        self.reject()
        for field in ("declared","scope_admitted"):
            new,_=fixture("b")
            new["evidence"]["plan_revision"][field]=False
            require_candidate_admission(self.con,new)

    def test_exact_denial_requires_original_immutable_evidence(self):
        self.reject()
        self.con.execute("DELETE FROM cognitive_cycles WHERE cycle_id='a'")
        with self.assertRaises(ValueError):require_candidate_admission(self.con,fixture("b")[0])

    def test_exact_denial_requires_retained_journal(self):
        self.reject()
        self.con.execute("DELETE FROM cognitive_decision_outcome_journal WHERE event_no=1")
        with self.assertRaises(ValueError):require_candidate_admission(self.con,fixture("b")[0])

    def test_exact_denial_detects_original_projection_change(self):
        self.reject()
        changed,_=fixture("a","changed")
        self.con.execute("UPDATE cognitive_cycles SET result_json=? WHERE cycle_id='a'",(json.dumps(changed),))
        with self.assertRaises(ValueError):require_candidate_admission(self.con,fixture("b")[0])

    def test_repeated_labels_renamed_graph_is_still_denied(self):
        def graph(a,b,c,d,changed=False):
            return {"declared":True,"entry_steps":[a,b],"steps":[
                {"id":a,"capability_id":"world.state","depends_on":[]},
                {"id":b,"capability_id":"world.state","depends_on":[]},
                {"id":c,"capability_id":"world.observe","depends_on":[a]},
                {"id":d,"capability_id":"world.observe","depends_on":[a if changed else b]}]}
        self.c["evidence"]["plan_graph"]=graph("a","b","c","d")
        self.con.execute("UPDATE cognitive_cycles SET result_json=? WHERE cycle_id='a'",(json.dumps(self.c),))
        self.reject()
        new,_=fixture("b",graph="renamed")
        new["evidence"]["plan_graph"]=graph("w","x","y","z")
        with self.assertRaisesRegex(PermissionError,"decision_rejected_unchanged_native_evidence"):
            require_candidate_admission(self.con,new)
        new["evidence"]["plan_graph"]=graph("w","x","y","z",changed=True)
        require_candidate_admission(self.con,new)

    def test_equivalence_search_exhaustion_holds_instead_of_permitting(self):
        from services.fabric.msc_decision_rejections import equivalent_graph
        graph={"declared":True,"entry_steps":["a","b"],"steps":[
            {"id":"a","capability_id":"world.state","depends_on":[]},
            {"id":"b","capability_id":"world.state","depends_on":[]}]}
        self.c["evidence"]["plan_graph"]=graph
        with self.assertRaisesRegex(PermissionError,"equivalence_search_exhausted"):
            equivalent_graph(self.c,self.c,[0])

class NativeRejectionPublicationTests(unittest.TestCase):
    def test_authenticated_denial_blocks_fresh_native_candidate_after_restart(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from contextlib import closing
        from datetime import timedelta
        from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
        from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
        from services.fabric.msc_logic_rules import LogicRuleStore
        from services.fabric.msc_memory_fabric import MemoryFabricStore
        from services.fabric.msc_world_model import WorldModelStore
        from services.fabric import msc_reasoning_request as request
        from services.fabric import msc_plan_approval as approval
        from services.fabric.msc_context_manifest import bind_preflight,ContextHold
        from services.fabric.msc_goal_normalization import SCHEMA as GOAL
        from services.fabric.msc_plan_graph import SCHEMA as GRAPH
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            fabric=ExpandedCognitiveFabricStore(root/"fabric.sqlite3")
            logic=LogicRuleStore(root/"logic.sqlite3")
            memory=MemoryFabricStore(root/"memory.sqlite3",fabric)
            world=WorldModelStore(root/"world.sqlite3",fabric,memory)
            memory.encode(kind="semantic",subject="Fixture evidence",content="Review fixture evidence",
                          source_kind="fixture",source_ref="fixture-memory")
            world.observe(kind="sensor",name="Fixture evidence",state={"ready":True},
                          source_kind="fixture",source_ref="fixture-world",entity_id="fixture-world")
            engine=CognitiveCycleEngine(root/"cycles.sqlite3",fabric,logic,memory,world)
            token="test-scope-"+"s"*40
            review_token="test-review-"+"r"*40
            headers={"Authorization":"Bearer "+token}
            body={"goal":"Review fixture evidence","constraints":[],"contract_revision":1,
                "observations":{"fixture_input":True,
                    "plan_targets":{"schema":"MSC-DECISION-SCOPE-1.0","maximum_records":1,"steps":[{"step_id":"a","entity_ids":["fixture-world"]}]},
                    "goal_contract":{"schema":GOAL,"outcome":"Review fixture evidence","scope":"legacy-shared",
                        "effect":"read_only","permission":"review_only","completion_checks":[{"fact":"fixture_input","op":"eq","value":True}]},
                    "plan_graph":{"schema":GRAPH,"entry_steps":["a"],"steps":[{"id":"a","goal_ref":"root","required":True,
                        "depends_on":[],"capability_id":"world.state","capability_revision":1,"cost_ref":None,"risk_ref":None}]}},
                "reasoning_request":{"schema":request.SCHEMA,"output_schema":request.OUTPUT_SCHEMA,
                    "evidence_scope":{"project":"legacy-shared","sources":list(request.SOURCE_LANES)},"budget":dict(request.NATIVE_BUDGET)}}
            with patch.dict("os.environ",{request.TOKEN_HASH_ENV:hashlib.sha256(token.encode()).hexdigest()}):
                inputs,preflight=request.preflight_http(body,headers)
                with bind_preflight(preflight,entrypoint="server_integrated"):
                    first=engine.run(**inputs)["cycle"]
                    from services.fabric.msc_decision_matrix import DecisionEvidenceStore
                    matrices=DecisionEvidenceStore(root/"decisions.sqlite3",fabric,cycle_engine=engine)
                    matrices.build(first)
                    before=matrices.state()
                    self.assertEqual(before["recent"][0]["current_rejection_status"],"not_rejected")
                    self.assertTrue(before["bounded_review_queue"]["selected"])
                    pin=first["evidence"]["plan_revision"]
                    review_body={"cycle_id":first["cycle_id"],"project":"legacy-shared","scope_sha256":pin["scope_sha256"],
                        "revision_sha256":pin["revision_sha256"],"action":approval.ACTION}
                    grant={**review_body,"grant_id":"review-fixture","reviewer":"owner",
                        "token_sha256":hashlib.sha256(review_token.encode()).hexdigest(),
                        "expires_at":(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()}
                    review_headers={"Authorization":"Bearer "+review_token}
                    with patch.dict("os.environ",{approval.ENV:json.dumps([grant])}):
                        engine.record_plan_review(review_headers,review_body)
                        native=engine.inspect_execution_preconditions(review_headers,review_body)
                        self.assertFalse(native["execution_allowed"])
                        self.assertTrue(all(native["preflight"]["core_read_probes"].values()))
                        self.assertTrue(native["live_scope"]["all_declared_targets_matched"])
                        self.assertFalse(native["live_scope"]["actual_effect_verified"])
                        self.assertTrue(native["live_horizon_budget"]["actual_review_runtime_measured"])
                        self.assertTrue(native["live_parallel_review"]["sampled_wave_capacity_checked"])
                        engine.reject_decision(review_headers,review_body,"owner_review_denial")
                    after=matrices.state()
                    self.assertEqual(after["recent"][0]["current_rejection_status"],"denied")
                    self.assertEqual(after["recent"][0]["candidates"],before["recent"][0]["candidates"])
                    self.assertEqual(after["bounded_review_queue"]["selected"],[])
                    restarted=CognitiveCycleEngine(root/"cycles.sqlite3",fabric,logic,memory,world)
                    with self.assertRaises(ContextHold) as held:
                        restarted.run(**inputs)
                    self.assertIn("decision_rejected_unchanged_native_evidence",held.exception.gaps)
                    with closing(restarted._connect()) as con:
                        self.assertEqual(con.execute("SELECT COUNT(*) FROM cognitive_cycles").fetchone()[0],1)
                    logic.create_rule(name="changed fixture rule",when=[{"fact":"fixture_input","op":"eq","value":True}],
                                      then={"fixture_output":True},priority=50)
                    new=restarted.run(**inputs)["cycle"]
                    self.assertNotEqual(new["cycle_id"],first["cycle_id"])
                    self.assertFalse(new["action"]["may_execute"])

    def test_matrix_overlay_fails_closed_when_core_inventory_unavailable(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from services.fabric.msc_decision_matrix import DecisionEvidenceStore
        with tempfile.TemporaryDirectory() as directory:
            core=SimpleNamespace(decision_rejection_inventory=lambda ids:{"a":"denied","b":"not_rejected"})
            store=DecisionEvidenceStore(Path(directory)/"decisions.sqlite3",cycle_engine=core)
            for cid in ("a","b","c"):
                store.build({"cycle_id":cid,"goal":"Review fixture","candidate_plan":["Review"],"confidence":0.5})
            report=store.state()
            statuses={m["cycle_id"]:m["current_rejection_status"] for m in report["recent"]}
            self.assertEqual(statuses,{"a":"denied","b":"not_rejected","c":"unavailable"})
            allowed=next(m["matrix_id"] for m in report["recent"] if m["cycle_id"]=="b")
            self.assertTrue(report["bounded_review_queue"]["selected"])
            self.assertEqual({r["matrix_id"] for r in report["bounded_review_queue"]["selected"]},{allowed})
            def failed(ids):raise sqlite3.OperationalError("unavailable")
            core.decision_rejection_inventory=failed
            held=store.state()
            self.assertEqual(held["bounded_review_queue"]["selected"],[])
            self.assertEqual(len(held["recent"]),3)

    def test_matrix_excludes_corrected_without_rewriting_history(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from services.fabric.msc_decision_matrix import DecisionEvidenceStore
        with tempfile.TemporaryDirectory() as directory:
            statuses={"a":"not_rejected","b":"not_rejected"}
            core=SimpleNamespace(decision_rejection_inventory=lambda ids:statuses)
            store=DecisionEvidenceStore(Path(directory)/"decisions.sqlite3",cycle_engine=core)
            for cid in ("a","b"):
                store.build({"cycle_id":cid,"goal":"Review fixture","candidate_plan":["Review"],"confidence":0.5})
            before={m["cycle_id"]:m for m in store.state()["recent"]}
            statuses["a"]="corrected"
            after=store.state()
            rows={m["cycle_id"]:m for m in after["recent"]}
            self.assertEqual(rows["a"]["current_decision_status"],"corrected")
            self.assertEqual(rows["a"]["candidates"],before["a"]["candidates"])
            self.assertEqual(after["bounded_review_queue"]["corrected_matrices_excluded"],1)
            self.assertEqual({r["matrix_id"] for r in after["bounded_review_queue"]["selected"]},{rows["b"]["matrix_id"]})

    def test_matrix_without_core_is_diagnostic_only(self):
        import tempfile
        from pathlib import Path
        from services.fabric.msc_decision_matrix import DecisionEvidenceStore
        with tempfile.TemporaryDirectory() as directory:
            store=DecisionEvidenceStore(Path(directory)/"matrix.sqlite3")
            store.build({"cycle_id":"a","goal":"Review fixture","candidate_plan":["Review"],"confidence":0.5})
            result=store.state()
            self.assertEqual(result["recent"][0]["current_decision_status"],"not_checked")
            self.assertEqual(result["bounded_review_queue"]["selected"],[])
