"""Synthetic technical learning observation fixtures."""
import hashlib
import json
import os
import tempfile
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
            "principal":"fixture-principal","actions":["submit","view"],"observations":[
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


if __name__=="__main__":
    unittest.main()
