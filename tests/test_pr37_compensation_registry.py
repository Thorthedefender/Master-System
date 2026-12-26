import sqlite3
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from services.fabric.msc_compensation_registry import DDL,EVIDENCE_DDL,register,isolated_effect_match

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
class CompensationTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE cognitive_plan_checkpoints(cycle_id TEXT,step_id TEXT,PRIMARY KEY(cycle_id,step_id))")
        self.con.executescript(DDL)
        self.con.execute(EVIDENCE_DDL)
        self.c={"cycle_id":"c"};self.rev={"declared":True,"scope_admitted":True,"revision_sha256":"r","scope_sha256":"s"}
        self.review={"cycle_id":"c","revision_sha256":"r","operator_review_attested":True,"execution_approval":False,"receipt_sha256":"review"}
        self.rollback={"steps":[{"step_id":"a","compensation_capability_id":None,"compensation_revision":None,"compensation_catalog_matched":False,"status":"compensation_missing"}]}
        self.state={"cycle_id":"c","revision_sha256":"r","execution_allowed":False,"grants_authority":False,"checkpoints":[{"cycle_id":"c","revision_sha256":"r","status":"not_dispatched","execution_confirmed":False,"postcondition_verified":False,"step_id":"a","step_sha256":"step","checkpoint_sha256":"base"}],"reconciliation_held_steps":[]}
        for name,value in (("verify_cycle_plan_revision",self.rev),("verify_cycle_rollback",self.rollback),("recovery",self.state)):
            p=patch("services.fabric.msc_compensation_registry."+name,return_value=value);p.start();self.addCleanup(p.stop)
    def record(self):return register(self.con,self.c,"a",self.review,NOW)
    def test_review_never_effect_or_grant(self):
        r=self.record()
        self.assertIsNone(r["receipt"]["completed_effect_id"])
        self.assertIn("native_compensation_grant_missing",r["blockers"])
        self.assertFalse(r["execution_allowed"])
    def test_idempotent_registration(self):
        self.assertTrue(self.record()["created"])
        self.assertFalse(self.record()["created"])
    def test_changed_revision_denied(self):
        self.record();self.rev["revision_sha256"]="new";self.review["revision_sha256"]="new";self.state['revision_sha256']='new';self.state['checkpoints'][0]['revision_sha256']='new'
        with self.assertRaises(PermissionError):self.record()
    def test_uncertain_checkpoint_blocks(self):
        self.state["reconciliation_held_steps"]=["a"]
        self.assertIn("checkpoint_reconciliation_required",self.record()["blockers"])
    def test_foreign_or_execution_claiming_checkpoint_denied(self):
        self.state['cycle_id']='other'
        with self.assertRaises(ValueError):self.record()
        self.state['cycle_id']='c';self.state['checkpoints'][0]['execution_confirmed']=True
        with self.assertRaises(ValueError):self.record()
        self.assertEqual(self.con.execute('SELECT count(*) FROM cognitive_compensation_reviews').fetchone()[0],0)
    def test_wrong_review_denied(self):
        self.review["cycle_id"]="other"
        with self.assertRaises(PermissionError):self.record()
    def test_exact_synthetic_effect_and_stale_version(self):
        effect={"operation_id":"op","effect_id":"effect","scope_sha256":"scope","target_sha256":"target","effect_revision":2,"compensation_revision":1}
        self.assertTrue(isolated_effect_match(effect,effect,2)["isolated_binding_matched"])
        for key in ("operation_id","effect_id","target_sha256","scope_sha256"):
            self.assertFalse(isolated_effect_match(effect,{**effect,key:"other"},2)["isolated_binding_matched"])
        self.assertFalse(isolated_effect_match(effect,effect,3)["isolated_binding_matched"])
        self.assertFalse(isolated_effect_match(effect,effect,2)["execution_allowed"])
        with self.assertRaises(ValueError):isolated_effect_match(effect,effect,0)
        with self.assertRaises(ValueError):isolated_effect_match(effect,{**effect,'effect_revision':0},2)

    def test_native_rehearsal_is_not_committed_compensation(self):
        from services.fabric.msc_compensation_registry import native_rehearsal_review
        from services.fabric.msc_goal_normalization import digest
        registration=self.record()
        footprint={"effect":"potential_mutation"}
        rehearsal={"footprint_sha256":digest(footprint),"live_mutation_performed":False,
            "committed_effect_compensation_verified":False,"isolated_transaction_rollback_passed":True}
        rehearsal["rehearsal_sha256"]=digest(rehearsal)
        impact={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,
            "mutation_performed":False,"steps":[{"step_id":"a","native_footprint_available":True,"native_footprint":footprint,"isolated_transaction_rollback":rehearsal}]}
        impact["live_impact_sha256"]=digest(impact)
        result=native_rehearsal_review(self.c,"a",self.review,registration,impact)
        self.assertTrue(result["isolated_native_rollback_passed"])
        self.assertFalse(result["committed_effect_compensation_verified"])
        impact["steps"][0]["native_footprint"]={"effect":"read_only"}
        impact["live_impact_sha256"]=digest({k:v for k,v in impact.items() if k!="live_impact_sha256"})
        with self.assertRaises(ValueError):native_rehearsal_review(self.c,"a",self.review,registration,impact)

    def test_failed_registration_postcondition_rolls_back(self):
        self.con.execute("CREATE TRIGGER corrupt_registry AFTER INSERT ON cognitive_compensation_reviews BEGIN UPDATE cognitive_compensation_reviews SET receipt_json='{}'; END")
        with self.assertRaisesRegex(ValueError,"registry_postcondition"):self.record()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_compensation_reviews").fetchone()[0],0)

    def test_committed_rehearsal_binding_cannot_claim_live_effect(self):
        from services.fabric.msc_compensation_registry import native_rehearsal_review
        from services.fabric.msc_goal_normalization import digest
        registration=self.record()
        footprint={"target_identity_sha256":digest("target"),"expected_revision_increment":2}
        committed={"schema":"MSC-ISOLATED-COMMITTED-COMPENSATION-1.0","footprint_sha256":digest(footprint),
            "target_identity_sha256":footprint["target_identity_sha256"],"forward_revision":4,"compensation_revision":6,
            "isolated_forward_commit_verified":True,"isolated_target_restored":True,"isolated_original_event_preserved":True,"isolated_subscription_history_preserved":True,
            "stale_revision_rejected":True,"unrelated_effect_rejected":True,"replay_rejected":True,
            "isolated_committed_compensation_passed":True,"live_committed_effect_compensation_verified":False,
            "external_effects_reversed":False,"live_mutation_performed":False,"execution_allowed":False,"grants_authority":False}
        impact={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,
            "mutation_performed":False,"world_revision":2,"steps":[{"step_id":"a","native_footprint_available":True,
            "native_footprint":footprint,"isolated_committed_compensation":committed}]}
        def seal():
            committed["rehearsal_sha256"]=digest({k:v for k,v in committed.items() if k!="rehearsal_sha256"})
            impact["live_impact_sha256"]=digest({k:v for k,v in impact.items() if k!="live_impact_sha256"})
        seal()
        r=native_rehearsal_review(self.c,"a",self.review,registration,impact)
        self.assertTrue(r["isolated_committed_compensation_passed"])
        self.assertFalse(r["committed_effect_compensation_verified"])
        from services.fabric.msc_compensation_registry import retain_committed_rehearsal
        self.con.execute("BEGIN IMMEDIATE")
        first=retain_committed_rehearsal(self.con,self.c,"a",self.review,registration,impact,NOW)
        self.assertTrue(first["created"])
        self.assertFalse(retain_committed_rehearsal(self.con,self.c,"a",self.review,registration,impact,NOW)["created"])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_compensation_rehearsals").fetchone()[0],1)
        self.con.execute("UPDATE cognitive_compensation_rehearsals SET receipt_json='{}'")
        with self.assertRaisesRegex(ValueError,"history_changed"):
            retain_committed_rehearsal(self.con,self.c,"a",self.review,registration,impact,NOW)
        committed["isolated_subscription_history_preserved"]=False;seal()
        with self.assertRaisesRegex(ValueError,"committed_rehearsal_binding"):
            native_rehearsal_review(self.c,"a",self.review,registration,impact)
        committed["isolated_subscription_history_preserved"]=True
        committed["live_committed_effect_compensation_verified"]=True;seal()
        with self.assertRaisesRegex(ValueError,"committed_rehearsal_binding"):
            native_rehearsal_review(self.c,"a",self.review,registration,impact)
