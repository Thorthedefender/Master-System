import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.fabric.msc_conflict_fabric import ConflictResolutionStore
from services.fabric.msc_conflict_review import ENV,sha

TOKEN="fixture-conflict-review-"+"x"*32

class ScopedReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=ConflictResolutionStore(Path(tmp.name)/"conflicts.sqlite3")
        self.cycle={"cycle_id":"fixture","observations":{"ready":False},"logic":{"trace":[{"rule_id":"r","derived":{"ready":True}}]}}
        self.row=self.store.analyze(self.cycle)["conflicts"][0]
        selected=next(x for x in self.row["review_candidates"] if x["candidate"]["value"] is False)
        self.body={"conflict_id":self.row["conflict_id"],"snapshot_sha256":self.row["review_snapshot_sha256"],
                   "candidate_sha256":selected["candidate_sha256"],"notes":"Reviewed fixture evidence",
                   "evidence":{"reference":"fixture-receipt","claim_key":"ready","candidate_sha256":selected["candidate_sha256"],"statement":"Synthetic reviewed source statement"}}
        self.grant={"token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),"reviewer":"fixture-reviewer",
                    "conflict_id":self.row["conflict_id"],"cycle_id":"fixture","snapshot_sha256":self.body["snapshot_sha256"],
                    "candidate_sha256":self.body["candidate_sha256"],"evidence_ref":"fixture-receipt",
                    "evidence_sha256":sha(self.body["evidence"]),"expires_at":"2999-01-01T00:00:00+00:00"}
        self.headers={"Authorization":"Bearer "+TOKEN}

    def resolve(self,body=None,grant=None,headers=None):
        with patch.dict(os.environ,{ENV:json.dumps([self.grant if grant is None else grant])}):
            return self.store.resolve(self.row["conflict_id"],review=self.body if body is None else body,
                                      headers=self.headers if headers is None else headers)

    def test_no_grant_or_wrong_scope_leaves_open(self):
        with self.assertRaises(PermissionError): self.resolve(headers={})
        with self.assertRaises(PermissionError): self.resolve(grant={**self.grant,"cycle_id":"other"})
        self.assertEqual(self.store.get(self.row["conflict_id"])["status"],"open")

    def test_evidence_or_snapshot_changed_holds(self):
        for body in ({**self.body,"snapshot_sha256":"0"*64},
                     {**self.body,"evidence":{**self.body["evidence"],"statement":"different"}},
                     {**self.body,"notes":""}):
            with self.assertRaises(ValueError): self.resolve(body)
        self.assertEqual(self.store.get(self.row["conflict_id"])["status"],"open")

    def test_valid_attested_review_retains_all_candidates_and_receipt(self):
        result=self.resolve()["conflict"]
        self.assertEqual(result["status"],"resolved")
        self.assertEqual(result["candidates"],self.row["candidates"])
        receipt=result["resolution"]
        self.assertFalse(receipt["source_truth_verified"])
        self.assertFalse(receipt["authoritative_state_mutated"])
        self.assertEqual(receipt["correction_receipt_sha256"],sha({k:v for k,v in receipt.items() if k!="correction_receipt_sha256"}))
        with self.assertRaises(ValueError): self.resolve()

    def test_expired_grant_holds(self):
        with self.assertRaises(PermissionError): self.resolve(grant={**self.grant,"expires_at":"2000-01-01T00:00:00+00:00"})
        self.assertEqual(self.store.get(self.row["conflict_id"])["status"],"open")
