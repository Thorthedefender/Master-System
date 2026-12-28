"""Synthetic technical learning observation fixtures."""
import hashlib
import json
import os
import tempfile
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_store import HumanIdentityStore
from services.fabric import msc_technical_learning_review as learn


class TechnicalLearningTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=HumanIdentityStore(Path(temp.name)/"learning.sqlite3")
        self.token="synthetic-learning-"+"x"*32
        self.lesson={"subject":"service-a","kind":"service","lesson":"check_dependency","reason":"technical_error"}
        self.grant={"token_sha256":hashlib.sha256(self.token.encode()).hexdigest(),"project":"fixture-project",
            "principal":"fixture-principal","actions":["submit","view","review","configure","rollback","feedback","automation","retry"],"observations":[
                {"source_id":"fixture","source_revision":"v1","occurrence_id":o,"lesson":self.lesson,
                 "permission_ref":"explicit-fixture","evidence_receipt":"receipt-"+o,"retain_until":"9999-01-01"}
                for o in ("one","two")]}
        self.scope=self.authorize()

    def authorize(self,grant=None,project="fixture-project"):
        with patch.dict(os.environ,{"MSC_TECHNICAL_LEARNING_GRANTS":json.dumps([grant or self.grant])}):
            return learn.authorize("Bearer "+self.token,project)

    def body(self,occ):
        return {"source_id":"fixture","source_revision":"v1","occurrence_id":occ,
            "lesson":self.lesson,"evidence_receipt":"receipt-"+occ,"confirm":True}

    def test_occurrence_deduplication_and_restart(self):
        a=learn.submit(self.store,self.scope,self.body("one"))
        b=learn.submit(self.store,self.scope,self.body("two"))
        self.assertEqual(a["candidate_id"],b["candidate_id"])
        self.assertFalse(b["candidate_created"])
        self.assertFalse(learn.submit(self.store,self.scope,self.body("one"))["observation_created"])
        self.store=HumanIdentityStore(self.store.db_path)
        result=learn.inventory(self.store,self.scope)
        self.assertEqual(result["active_review_count"],1)
        self.assertEqual(result["visible_observation_count"],2)
        self.assertEqual(result["reason_counts"],{"technical_error":2})
        self.assertEqual(result["automatic_effects"],0)

    def test_permission_evidence_and_project_boundary(self):
        with self.assertRaises(PermissionError):
            learn.submit(self.store,self.scope,{**self.body("one"),"evidence_receipt":"wrong"})
        with self.assertRaises(PermissionError):
            learn.submit(self.store,self.scope,self.body("three"))
        with self.assertRaises(ValueError):
            learn.submit(self.store,self.scope,{**self.body("one"),"lesson":{**self.lesson,"person_trait":"x"}})
        learn.submit(self.store,self.scope,self.body("one"))
        other=self.authorize({**self.grant,"project":"other-project"},"other-project")
        self.assertEqual(learn.inventory(self.store,other)["active_review_count"],0)
        narrow=self.authorize({**self.grant,"observations":[]})
        self.assertEqual(learn.inventory(self.store,narrow)["visible_observation_count"],0)
        self.assertIsNone(learn.inventory(self.store,narrow)["age_profile"]["oldest_seconds"])

    def test_age_distribution(self):
        self.assertEqual(learn._age_profile([1,2,3,4,20]),
            {"oldest_seconds":20,"median_seconds":3,"p95_seconds":20})
        self.assertEqual(learn._age_profile([1,3])["median_seconds"],2)


    def configured(self,lesson="review_batch_limit",value=8,confidence=.8):
        self.lesson={"subject":"service-a","kind":"service","lesson":lesson,"reason":"technical_error"}
        for g in self.grant["observations"]:
            g.update(lesson=self.lesson,confidence=confidence,impact="configuration",
                proposed_value=value,feedback_receipt="feedback-"+g["occurrence_id"])
        self.scope=self.authorize()

    def review_body(self,cid,action="accept",operation="review-one"):
        p=learn.preview(self.store,self.scope,{"candidate_id":cid,"action":action})
        return {"candidate_id":cid,"action":action,"preview_token":p["preview_token"],"operation_key":operation,"confirm":True}

    def test_missing_confidence_and_protected_review(self):
        cid=learn.submit(self.store,self.scope,self.body("one"))["candidate_id"]
        p=learn.preview(self.store,self.scope,{"candidate_id":cid,"action":"accept"})
        self.assertFalse(p["policy"]["eligible"])
        self.assertEqual(p["policy"]["reason"],"confidence_missing_or_invalid")
        self.assertEqual(learn.inventory(self.store,self.scope)["states"],{"held":1})
        with self.assertRaises(ValueError):
            learn.decide(self.store,self.scope,self.review_body(cid))
        result=learn.calibration([(0.1,False),(.8,True),(1,True),(None,False),(float("nan"),True)])
        self.assertEqual(result["invalid"],2)
        self.assertEqual(result["bins"][4]["accuracy"],1)
        self.assertEqual(result["bins"][4]["count"],2)

    def test_atomic_configuration_approval_feedback_and_rollback(self):
        self.configured()
        cid=learn.submit(self.store,self.scope,self.body("one"))["candidate_id"]
        p=learn.preview(self.store,self.scope,{"candidate_id":cid,"action":"accept"})
        self.assertEqual(p["evaluation"]["fixture"],learn.FIXTURE)
        self.assertEqual(p["current_value"],5)
        self.assertEqual(p["proposed_value"],8)
        body=self.review_body(cid)
        result=learn.decide(self.store,self.scope,body)
        self.assertEqual(result["configuration"]["new_value"],8)
        self.assertFalse(result["native_effect"])
        self.assertTrue(learn.decide(self.store,self.scope,body)["idempotent_replay"])
        fb={**{k:self.body("one")[k] for k in learn.KEY_FIELDS},"candidate_id":cid,
            "config_version":1,"outcome":"improved","feedback_receipt":"feedback-one","confirm":True}
        self.assertFalse(learn.feedback(self.store,self.scope,fb)["idempotent_replay"])
        self.assertTrue(learn.feedback(self.store,self.scope,fb)["idempotent_replay"])
        with self.assertRaises(ValueError):
            learn.feedback(self.store,self.scope,{**fb,"outcome":"regressed"})
        rp=learn.rollback_preview(self.store,self.scope,{"candidate_id":cid})
        rb={"candidate_id":cid,"preview_token":rp["preview_token"],"operation_key":"rollback-one","confirm":True}
        self.assertEqual(learn.rollback_commit(self.store,self.scope,rb)["configuration"]["new_value"],5)
        self.assertTrue(learn.rollback_commit(self.store,self.scope,rb)["idempotent_replay"])
        self.assertEqual(learn.inventory(self.store,self.scope)["retired_count"],1)

    def test_review_scope_and_evidence_snapshot(self):
        self.configured()
        cid=learn.submit(self.store,self.scope,self.body("one"))["candidate_id"]
        body=self.review_body(cid)
        learn.submit(self.store,self.scope,self.body("two"))
        with self.assertRaisesRegex(ValueError,"preview_changed"):
            learn.decide(self.store,self.scope,body)
        narrow=self.authorize({**self.grant,"observations":self.grant["observations"][:1]})
        with self.assertRaises(PermissionError):
            learn.preview(self.store,narrow,{"candidate_id":cid,"action":"accept"})
        unauthorized=self.authorize({**self.grant,"actions":["submit","view","review"]})
        with self.assertRaises(PermissionError):
            learn.preview(self.store,unauthorized,{"candidate_id":cid,"action":"accept"})

    def test_conflicting_config_values_and_decline_terminal(self):
        self.configured()
        self.grant["observations"][1]["proposed_value"]=9
        self.scope=self.authorize()
        cid=learn.submit(self.store,self.scope,self.body("one"))["candidate_id"]
        learn.submit(self.store,self.scope,self.body("two"))
        p=learn.preview(self.store,self.scope,{"candidate_id":cid,"action":"accept"})
        self.assertEqual(p["policy"]["reason"],"conflicting_observations")
        self.assertFalse(p["policy"]["eligible"])
        learn.decide(self.store,self.scope,self.review_body(cid,"decline"))
        self.assertEqual(learn.submit(self.store,self.scope,self.body("one"))["state"],"declined")
        self.assertEqual(learn.inventory(self.store,self.scope)["active_review_count"],0)

    def test_batch_review_stale_guard_and_notice_deduplication(self):
        self.configured()
        cid=learn.submit(self.store,self.scope,self.body("one"))["candidate_id"]
        notice=learn.notifications(self.store,self.scope)["items"][0]["notification_id"]
        p=learn.batch_preview(self.store,self.scope,{"candidate_ids":[cid],"action":"accept"})
        self.assertEqual(p["eligible"],1)
        learn.submit(self.store,self.scope,self.body("two"))
        self.assertEqual(learn.notifications(self.store,self.scope)["items"][0]["notification_id"],notice)
        body={"candidate_ids":[cid],"action":"accept","preview_token":p["preview_token"],
            "operation_key":"batch-one","confirm":True}
        with self.assertRaises(ValueError):
            learn.batch_decide(self.store,self.scope,body)
        p=learn.batch_preview(self.store,self.scope,{"candidate_ids":[cid],"action":"accept"})
        body["preview_token"]=p["preview_token"]
        self.assertEqual(learn.batch_decide(self.store,self.scope,body)["applied"],1)
        self.assertTrue(learn.batch_decide(self.store,self.scope,body)["idempotent_replay"])
        self.assertEqual(learn.notifications(self.store,self.scope)["items"],[])

    def test_config_receipt_fault_rolls_back(self):
        self.configured()
        cid=learn.submit(self.store,self.scope,self.body("one"))["candidate_id"]
        body=self.review_body(cid)
        with self.store.connect() as c:
            c.execute("""CREATE TRIGGER fixture_review_fault BEFORE INSERT ON technical_learning_receipt
                BEGIN SELECT RAISE(ABORT,'fixture fault'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            learn.decide(self.store,self.scope,body)
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM technical_learning_config").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT count(*) FROM technical_learning_config_history").fetchone()[0],0)
            c.execute("DROP TRIGGER fixture_review_fault")
        self.assertEqual(learn.inventory(self.store,self.scope)["states"],{"pending":1})
        self.assertEqual(learn.decide(self.store,self.scope,body)["state"],"accepted")

    def test_explicit_supersession_and_protected_automation_switch(self):
        self.configured()
        cid=learn.submit(self.store,self.scope,self.body("one"))["candidate_id"]
        body=self.review_body(cid)
        newer={**self.grant["observations"][0],"source_revision":"v2","supersedes_revision":"v1",
            "evidence_receipt":"receipt-new"}
        self.grant["observations"].append(newer)
        self.scope=self.authorize()
        learn.submit(self.store,self.scope,{**self.body("one"),"source_revision":"v2","evidence_receipt":"receipt-new"})
        self.assertEqual(learn.inventory(self.store,self.scope)["visible_observation_count"],1)
        with self.assertRaises(ValueError):
            learn.decide(self.store,self.scope,body)
        switch=learn.automation_switch(self.store,self.scope,{"enabled":True,"revision":0,"confirm":True})
        self.assertFalse(switch["automatic_worker_active"])
        self.assertTrue(learn.automation_status(self.store,self.scope)["protected_approval_required"])
        self.assertFalse(learn.preview(self.store,self.scope,{"candidate_id":cid,"action":"accept"})["policy"]["automatic_effect_permitted"])
        self.assertFalse(learn.automation_switch(self.store,self.scope,{"enabled":False,"revision":1,"confirm":True})["enabled"])

    def test_retry_budget_and_restart(self):
        self.configured()
        error=sqlite3.OperationalError("fixture busy")
        error.sqlite_errorcode=sqlite3.SQLITE_BUSY
        with patch.object(learn,"submit",side_effect=error):
            for i in range(learn.MAX_ATTEMPTS):
                result=learn.retry_submit(self.store,self.scope,self.body("one"))
                self.assertEqual(result["attempts"],i+1)
        self.assertEqual(result["state"],"dead_letter")
        self.store=HumanIdentityStore(self.store.db_path)
        self.assertEqual(learn.retry_submit(self.store,self.scope,self.body("one"))["state"],"dead_letter")
        self.assertEqual(learn.retry_inventory(self.store,self.scope)["reasons"],{"retry_budget_exhausted":1})


    def test_accepted_projection_integrity_and_redacted_audit(self):
        self.configured()
        cid=learn.submit(self.store,self.scope,self.body("one"))["candidate_id"]
        learn.decide(self.store,self.scope,self.review_body(cid))
        self.assertEqual(learn.audit(self.store,self.scope)["accepted_count"],1)
        with self.store.connect() as c:
            c.execute("UPDATE technical_learning_config SET value=9")
        result=learn.audit(self.store,self.scope)
        self.assertEqual(result["accepted_count"],0)
        self.assertEqual(result["states"],{"held":1})
        self.assertNotIn(cid,json.dumps(result))
        self.assertNotIn("service-a",json.dumps(result))

    def test_routine_pass_preserves_protected_review(self):
        self.grant["observations"][0].update(confidence=.9,impact="read_only",automation_allowed=True)
        self.grant["observations"][1].update(confidence=.9,impact="read_only",automation_allowed=False)
        self.scope=self.authorize()
        with self.assertRaises(PermissionError):
            learn.routine_pass(self.store,self.scope,[self.body("one")])
        learn.automation_switch(self.store,self.scope,{"enabled":True,"revision":0,"confirm":True})
        result=learn.routine_pass(self.store,self.scope,[self.body("one"),self.body("two")])
        self.assertFalse(result["automatic_approval"])
        self.assertEqual(result["items"][1]["reason"],"protected_review_required")
        self.assertEqual(learn.inventory(self.store,self.scope)["accepted_count"],0)
        self.assertEqual(learn.inventory(self.store,self.scope)["visible_observation_count"],1)


if __name__=="__main__":
    unittest.main()
