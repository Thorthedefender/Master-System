"""Durable review-run receipt repair regressions (PR37-154, no execution)."""
import json
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from services.fabric import msc_autonomy_budget as budget
from services.fabric import msc_autonomy_runs as runs
from services.fabric import msc_autonomy_modes as modes
from services.fabric import msc_plan_approval as approval
from services.fabric import msc_plan_revision as revision
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_planning_acceptance import fixture,init,authorize,NOW as REAL_NOW
from tests.test_pr37_autonomy_budget import LIMIT,ENV
from tests import test_pr37_autonomy_runs as fixtures
NOW=fixtures.NOW

def reseal_unstarted(con,mutate):
    """Test-only corruption rewrites whole local self-consistent receipt chain."""
    run,_,term,base=runs.load(con,"run")
    assert term is None
    assert not budget.load(con,"run")[2]
    mutate(run["binding"])
    run["binding_sha256"]=digest(run["binding"])
    base["binding_sha256"]=run["binding_sha256"]
    base=budget.seal({k:v for k,v in base.items() if k!="budget_sha256"},"budget_sha256")
    run["budget_sha256"]=base["budget_sha256"]
    run=runs.seal({k:v for k,v in run.items() if k!="run_sha256"},"run_sha256")
    con.execute("UPDATE cognitive_autonomy_budgets SET receipt_json=? WHERE run_id='run'",(json.dumps(base,sort_keys=True),))
    cp=runs.checkpoint(run,*budget.load(con,"run"))
    con.execute("UPDATE cognitive_autonomy_runs SET run_json=?,checkpoint_json=? WHERE run_id='run'",
                (json.dumps(run,sort_keys=True),json.dumps(cp,sort_keys=True)))
    return run,cp

class ReceiptIntegrityTests(unittest.TestCase):
    setUp=fixtures.RunTests.setUp
    open=fixtures.RunTests.open
    def test_duplicate_raw_field_denied_even_if_last_value_matches_digest(self):
        self.open()
        raw=self.con.execute("SELECT run_json FROM cognitive_autonomy_runs").fetchone()[0]
        poisoned='{"execution_allowed": true,'+raw[1:]
        self.con.execute("UPDATE cognitive_autonomy_runs SET run_json=?",(poisoned,))
        with self.assertRaises(ValueError):runs.load(self.con,"run")
    def test_extra_resealed_terminal_field_denied(self):
        self.open()
        r=runs.close(self.con,"run","review_closed",NOW)
        material={k:v for k,v in r.items() if k!="terminal_sha256"}
        material["external_effect_verified"]=True
        poisoned=runs.seal(material,"terminal_sha256")
        self.con.execute("UPDATE cognitive_autonomy_runs SET terminal_json=?",(json.dumps(poisoned),))
        with self.assertRaises(ValueError):runs.recover(self.con,"run",NOW)
    def test_invalid_terminal_cannot_be_treated_as_absent(self):
        self.open()
        terminal=runs.close(self.con,"run","review_closed",NOW)
        bad={k:v for k,v in terminal.items() if k!="terminal_sha256"}
        bad["reason"]=["review_closed"]
        for raw in (json.dumps(runs.seal(bad,"terminal_sha256")), " "*runs.MAX_RECEIPT+json.dumps(terminal)):
            self.con.execute("UPDATE cognitive_autonomy_runs SET terminal_json=?",(raw,))
            with self.assertRaises(ValueError):runs.load(self.con,"run")
    def test_partial_active_key_pair_denied(self):
        self.open()
        def mutate(binding):
            binding.pop("active_revision_material")
            binding["active_key_sha256"]=digest("invented key")
        reseal_unstarted(self.con,mutate)
        with self.assertRaises(ValueError):runs.load(self.con,"run")
    def test_duplicate_nested_binding_field_and_oversize_denied(self):
        self.open()
        raw=self.con.execute("SELECT run_json FROM cognitive_autonomy_runs").fetchone()[0]
        poisoned=raw.replace('"binding": {','"binding": {"project": "foreign",',1)
        self.assertNotEqual(poisoned,raw)
        self.con.execute("UPDATE cognitive_autonomy_runs SET run_json=?",(poisoned,))
        with self.assertRaises(ValueError):runs.load(self.con,"run")
        self.con.execute("UPDATE cognitive_autonomy_runs SET run_json=?",(" "*runs.MAX_RECEIPT+raw,))
        with self.assertRaises(ValueError):runs.load(self.con,"run")
    def test_legacy_pair_absent_is_still_held(self):
        self.open()
        def mutate(binding):
            binding.pop("active_revision_material")
            binding.pop("active_key_sha256")
        legacy,_=reseal_unstarted(self.con,mutate)
        saved=runs.recover(self.con,"run",NOW)
        self.assertEqual(saved["run"],legacy)
        self.assertEqual(saved["status"],"held_for_explicit_revalidation")
        self.assertFalse(saved["automatic_resume_allowed"])
        self.assertFalse(saved["grants_authority"])

class NativeRunIntegrityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/"native.sqlite3"
        self.cycle=fixture("native-cycle")
        init(path,[self.cycle])
        self.con=sqlite3.connect(path);self.addCleanup(self.con.close)
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript(budget.DDL+runs.DDL+modes.DDL)
        self.con.execute("BEGIN IMMEDIATE")
        receipt,_,_,_=authorize(self.cycle)
        approval.store_or_check(self.con,receipt,record=True,now=REAL_NOW)
        mode_material={"schema":modes.SCHEMA,"revision":1,"previous_mode":"OFF",
            "previous_sha256":modes.genesis()["mode_sha256"],"mode":"OBSERVE",
            "grant_fingerprint":digest("test historical grant"),
            "expires_at":(REAL_NOW+timedelta(minutes=1)).isoformat(),"changed_at":REAL_NOW.isoformat(),
            "execution_allowed":False,"grants_authority":False}
        mode={**mode_material,"mode_sha256":digest(mode_material)}
        self.mode=mode
        self.review=receipt
        self.con.execute("INSERT INTO cognitive_autonomy_modes VALUES(?,?,?)",
                         (1,mode["previous_sha256"],json.dumps(mode,sort_keys=True)))
        pin=revision.verify_cycle_plan_revision(self.cycle)
        self.admission={"cycle_id":self.cycle["cycle_id"],"project":self.cycle["runtime_context"]["project"],
            "revision_sha256":pin["revision_sha256"],"scope_sha256":pin["scope_sha256"],
            "mode_revision":1,"mode_sha256":mode["mode_sha256"],"mode":"OBSERVE",
            "review_receipt_sha256":receipt["receipt_sha256"],"claim_allowed":False,"invocation_allowed":False,
            "execution_allowed":False}
        self.admission["admission_sha256"]=digest(self.admission)
    def open(self):
        return runs.open_run(self.con,"run",self.cycle,self.admission,LIMIT,REAL_NOW+timedelta(seconds=5),REAL_NOW,environ=ENV)
    def test_native_resealed_scope_replay_denied(self):
        self.open()
        def mutate(binding):
            binding["scope_sha256"]=digest("other scope")
            binding["active_key_sha256"]=runs.active_key(binding,binding["active_revision_material"])
        reseal_unstarted(self.con,mutate)
        with self.assertRaises(ValueError):runs.load(self.con,"run")
    def test_native_resealed_mode_pin_denied(self):
        self.open()
        reseal_unstarted(self.con,lambda binding:binding.update(mode_sha256=digest("invented mode")))
        with self.assertRaises(ValueError):runs.load(self.con,"run")
    def test_native_resealed_allowlist_pin_denied(self):
        self.open()
        reseal_unstarted(self.con,lambda binding:binding.update(allowlist_sha256=digest("foreign allowlist")))
        with self.assertRaises(ValueError):runs.load(self.con,"run")
    def change_mode(self,changed):
        first=self.mode
        material={**first,"revision":2,"previous_mode":first["mode"],"previous_sha256":first["mode_sha256"],
            "mode":"PROPOSE","grant_fingerprint":digest("next grant"),"changed_at":changed.isoformat()}
        material.pop("mode_sha256")
        mode={**material,"mode_sha256":digest(material)}
        self.con.execute("INSERT INTO cognitive_autonomy_modes VALUES(?,?,?)",
                         (2,mode["previous_sha256"],json.dumps(mode,sort_keys=True)))
        return mode
    def test_native_historical_superseded_mode_denied(self):
        # The old receipt was valid before both the successor and the run.
        mode1={**self.mode,"changed_at":(REAL_NOW-timedelta(seconds=2)).isoformat()}
        mode1.pop("mode_sha256");mode1["mode_sha256"]=digest(mode1)
        self.mode=mode1
        self.con.execute("UPDATE cognitive_autonomy_modes SET receipt_json=? WHERE revision=1",
                         (json.dumps(mode1,sort_keys=True),))
        mode2=self.change_mode(REAL_NOW-timedelta(seconds=1))
        self.admission.update(mode_revision=2,mode_sha256=mode2["mode_sha256"],mode=mode2["mode"])
        self.admission["admission_sha256"]=digest({k:v for k,v in self.admission.items() if k!="admission_sha256"})
        self.open()
        reseal_unstarted(self.con,lambda binding:binding.update(mode_revision=1,mode_sha256=mode1["mode_sha256"],mode=mode1["mode"]))
        with self.assertRaises(ValueError):runs.load(self.con,"run")
    def test_native_mode_changed_after_open_and_same_clock_history_remain_held(self):
        self.open()
        self.change_mode(REAL_NOW)
        recovered=runs.recover(self.con,"run",REAL_NOW+timedelta(seconds=1))
        self.assertEqual(recovered["run"]["binding"]["mode"],"OBSERVE")
        self.assertFalse(recovered["automatic_resume_allowed"])
    def test_native_mode_changed_at_open_rejects_stale_admission(self):
        self.change_mode(REAL_NOW)
        with self.assertRaises(ValueError):self.open()
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_autonomy_budgets").fetchone()[0],0)
    def test_native_superseded_mode_cannot_charge_historical_run(self):
        from tests.test_pr37_autonomy_budget import COST
        self.open()
        self.change_mode(REAL_NOW)
        with self.assertRaises(ValueError):
            runs.charge(self.con,"run",self.cycle,self.admission,"attempt",None,COST,REAL_NOW,environ=ENV)
        self.assertEqual(len(budget.load(self.con,"run")[2]),0)
    def test_native_revoked_review_cannot_charge_historical_run(self):
        from tests.test_pr37_autonomy_budget import COST
        self.open()
        approval.revoke(self.con,self.review,REAL_NOW)
        with self.assertRaises(ValueError):
            runs.charge(self.con,"run",self.cycle,self.admission,"attempt",None,COST,REAL_NOW,environ=ENV)
        self.assertEqual(len(budget.load(self.con,"run")[2]),0)
    def test_native_review_revoked_before_open_denied(self):
        self.con.execute("UPDATE cognitive_plan_review_approvals SET created_at=?",((REAL_NOW-timedelta(seconds=2)).isoformat(),))
        approval.revoke(self.con,self.review,REAL_NOW-timedelta(seconds=1))
        with self.assertRaises(ValueError):self.open()
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_autonomy_runs").fetchone()[0],0)
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_autonomy_budgets").fetchone()[0],0)
    def test_native_review_revoked_after_open_remains_held(self):
        self.open()
        approval.revoke(self.con,self.review,REAL_NOW+timedelta(seconds=1))
        saved=runs.recover(self.con,"run",REAL_NOW+timedelta(seconds=2))
        self.assertEqual(saved["status"],"held_for_explicit_revalidation")
        self.assertFalse(saved["grants_authority"])
        raw=self.con.execute("SELECT receipt_json FROM cognitive_plan_review_revocations").fetchone()[0]
        self.con.execute("UPDATE cognitive_plan_review_revocations SET receipt_json=?",('{"execution_allowed":true,'+raw[1:],))
        with self.assertRaises(ValueError):runs.load(self.con,"run")
    def test_native_resealed_review_pin_denied(self):
        self.open()
        reseal_unstarted(self.con,lambda binding:binding.update(review_receipt_sha256=digest("invented review")))
        with self.assertRaises(ValueError):runs.load(self.con,"run")
    def test_native_missing_registered_revision_and_corrupt_cycle_denied(self):
        self.open()
        row=self.con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(self.cycle["cycle_id"],)).fetchone()[0]
        self.con.execute("UPDATE cognitive_cycles SET result_json=? WHERE cycle_id=?",('{"goal":"forged",'+row[1:],self.cycle["cycle_id"]))
        with self.assertRaises(ValueError):runs.load(self.con,"run")
        self.con.execute("UPDATE cognitive_cycles SET result_json=? WHERE cycle_id=?",(row,self.cycle["cycle_id"]))
        self.con.execute("DELETE FROM cognitive_plan_revision_ledger WHERE cycle_id=?",(self.cycle["cycle_id"],))
        with self.assertRaises(ValueError):runs.load(self.con,"run")
    def test_native_duplicate_review_json_denied(self):
        self.open()
        raw=self.con.execute("SELECT receipt_json FROM cognitive_plan_review_approvals").fetchone()[0]
        self.con.execute("UPDATE cognitive_plan_review_approvals SET receipt_json=?",('{"execution_approval":true,'+raw[1:],))
        with self.assertRaises(ValueError):runs.load(self.con,"run")
    def test_native_open_rejects_unanchored_scope_atomically(self):
        invalid={**self.admission,"scope_sha256":digest("foreign scope")}
        invalid["admission_sha256"]=digest({k:v for k,v in invalid.items() if k!="admission_sha256"})
        with self.assertRaises(PermissionError):
            runs.open_run(self.con,"run",self.cycle,invalid,LIMIT,REAL_NOW+timedelta(seconds=5),REAL_NOW,environ=ENV)
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_autonomy_runs").fetchone()[0],0)
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_autonomy_budgets").fetchone()[0],0)
    def test_native_recovery_after_review_expiry_remains_read_only(self):
        opened=self.open()
        from tests.test_pr37_autonomy_budget import COST
        charged=runs.charge(self.con,"run",self.cycle,self.admission,"attempt",None,COST,REAL_NOW,environ=ENV)
        self.assertEqual(charged["checkpoint"]["attempt_count"],1)
        self.con.commit()
        self.con.execute("BEGIN IMMEDIATE")
        recovered=runs.recover(self.con,"run",REAL_NOW+timedelta(minutes=10))
        self.assertEqual(recovered["run"],opened["run"])
        self.assertTrue(recovered["deadline_elapsed"])
        self.assertFalse(recovered["automatic_resume_allowed"])
        terminal=runs.close(self.con,"run","expired",REAL_NOW+timedelta(minutes=10))
        self.assertFalse(terminal["actual_outcome_verified"])
        self.assertFalse(terminal["grants_authority"])

class NativeEngineRunIntegrityTests(unittest.TestCase):
    def test_authenticated_native_run_restart_and_mode_revocation(self):
        """Real registered cycle, native admission, charge and explicit local closure."""
        import hashlib
        from datetime import datetime,timezone
        from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
        from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
        from services.fabric.msc_logic_rules import LogicRuleStore
        from services.fabric.msc_memory_fabric import MemoryFabricStore
        from services.fabric.msc_world_model import WorldModelStore
        from services.fabric import msc_reasoning_request as request
        from services.fabric.msc_context_manifest import bind_preflight
        from services.fabric.msc_goal_normalization import SCHEMA as GOAL
        from services.fabric.msc_plan_graph import SCHEMA as GRAPH
        from tests.test_pr37_autonomy_budget import COST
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
            mode_token="test-mode-"+"m"*40
            headers={"Authorization":"Bearer "+token}
            body={"goal":"Review fixture evidence","constraints":[],"contract_revision":1,
                "observations":{"fixture_input":True,
                    "plan_targets":{"schema":"MSC-DECISION-SCOPE-1.0","maximum_records":1,"steps":[{"step_id":"a","entity_ids":["fixture-world"]}]},
                    "goal_contract":{"schema":GOAL,"outcome":"Review fixture evidence","scope":"legacy-shared",
                        "effect":"read_only","permission":"review_only","completion_checks":[{"fact":"fixture_input","op":"eq","value":True}]},
                    "plan_graph":{"schema":GRAPH,"entry_steps":["a"],"steps":[{"id":"a","goal_ref":"root","required":True,
                        "depends_on":[],"capability_id":"master.runtime-contract","capability_revision":1,"cost_ref":None,"risk_ref":None}]}},
                "reasoning_request":{"schema":request.SCHEMA,"output_schema":request.OUTPUT_SCHEMA,
                    "evidence_scope":{"project":"legacy-shared","sources":list(request.SOURCE_LANES)},"budget":dict(request.NATIVE_BUDGET)}}
            with patch.dict("os.environ",{request.TOKEN_HASH_ENV:hashlib.sha256(token.encode()).hexdigest()}):
                inputs,preflight=request.preflight_http(body,headers)
                with bind_preflight(preflight,entrypoint="server_integrated"):
                    cycle=engine.run(**inputs)["cycle"]
                    pin=cycle["evidence"]["plan_revision"]
                    review_body={"cycle_id":cycle["cycle_id"],"project":"legacy-shared","scope_sha256":pin["scope_sha256"],
                        "revision_sha256":pin["revision_sha256"],"action":approval.ACTION}
                    expires=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()
                    grant={**review_body,"grant_id":"review-fixture","reviewer":"owner",
                        "token_sha256":hashlib.sha256(review_token.encode()).hexdigest(),"expires_at":expires}
                    mode_grant={"grant_id":"mode-fixture","operator":"owner","token_sha256":hashlib.sha256(mode_token.encode()).hexdigest(),
                        "expected_revision":0,"target_mode":"OBSERVE","expires_at":expires}
                    review_headers={"Authorization":"Bearer "+review_token}
                    limits={**LIMIT,"elapsed_ms":30000}
                    with patch.dict("os.environ",{approval.ENV:json.dumps([grant]),modes.ENV:json.dumps([mode_grant]),budget.ENV:json.dumps(limits)}):
                        engine.record_plan_review(review_headers,review_body)
                        mode=engine.change_autonomy_mode({"Authorization":"Bearer "+mode_token},{"expected_revision":0,"target_mode":"OBSERVE"})
                        action={"action":"inspect_runtime_contract","capability_id":"master.runtime-contract","capability_revision":1,
                            "mode_revision":mode["revision"],"mode_sha256":mode["mode_sha256"],"cycle_id":cycle["cycle_id"],
                            "revision_sha256":pin["revision_sha256"],"scope_sha256":pin["scope_sha256"],"step_id":"a","project":"legacy-shared"}
                        opened=engine.open_autonomy_review_run(review_headers,review_body,action,limits)
                        rid=opened["run"]["run_id"]
                        charged=engine.charge_autonomy_review_attempt(review_headers,review_body,action,rid,"attempt",COST)
                        self.assertEqual(charged["checkpoint"]["attempt_count"],1)
                        self.assertFalse(charged["execution_allowed"])
                        restarted=CognitiveCycleEngine(root/"cycles.sqlite3",fabric,logic,memory,world)
                        recovered=restarted.recover_autonomy_review_run(rid)
                        self.assertEqual(recovered["status"],"held_for_explicit_revalidation")
                        self.assertFalse(recovered["automatic_resume_allowed"])
                        with patch.dict("os.environ",{modes.ENV:"[]"}):
                            closed=restarted.recover_autonomy_review_run(rid)
                            self.assertEqual(closed["status"],"terminal")
                            self.assertEqual(closed["terminal"]["reason"],"mode_changed")
                            self.assertFalse(closed["external_execution_recovered"])
