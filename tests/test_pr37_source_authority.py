import hashlib
import json
import os
import tempfile
from unittest.mock import patch
from services.fabric.msc_conflict_review import ENV,sha
import unittest
from pathlib import Path

from services.fabric.msc_conflict_fabric import ConflictResolutionStore


class SourceAuthorityTests(unittest.TestCase):
    def test_conflicting_sources_preserved_and_new_source_reopens(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ConflictResolutionStore(Path(tmp) / "conflicts.db")
            cycle = {"cycle_id": "a", "observations": {"queue": 99},
                     "logic": {"trace": [{"rule_id": "r", "proposed": {"queue": 99}},
                                         {"rule_id": "r", "proposed": {"queue": 99}}]},
                     "world_context": {"relevant_entities": [{"entity_id": "service-a",
                         "name": "service", "confidence": .1, "state": {"queue": 2},
                         "freshness": {"current_evidence_eligible": True}}]}}
            conflict = store.analyze(cycle)["conflicts"][0]
            self.assertEqual(conflict["claim_key"], "queue")
            self.assertEqual(conflict["candidates"][0]["value"], 2)
            self.assertEqual(len(conflict["candidates"]), 3)
            self.assertIsNone(conflict["authority_review"]["automatic_winner"])
            with self.assertRaises(PermissionError):
                store.resolve(conflict["conflict_id"],selected_value=42)
            token="synthetic-conflict-source-review-"+"x"*32
            chosen=next(x for x in conflict["review_candidates"] if x["candidate"]["value"]==2)
            evidence={"reference":"fixture-source","claim_key":"queue","candidate_sha256":chosen["candidate_sha256"],
                "statement":"Reviewed synthetic source statement"}
            review={"conflict_id":conflict["conflict_id"],"snapshot_sha256":conflict["review_snapshot_sha256"],
                "candidate_sha256":chosen["candidate_sha256"],"evidence":evidence,"notes":"Synthetic scoped review"}
            grant={"token_sha256":hashlib.sha256(token.encode()).hexdigest(),"reviewer":"fixture-reviewer",
                "conflict_id":conflict["conflict_id"],"cycle_id":"a","snapshot_sha256":review["snapshot_sha256"],
                "candidate_sha256":review["candidate_sha256"],"evidence_sha256":sha(evidence),
                "evidence_ref":"fixture-source","expires_at":"2999-01-01T00:00:00+00:00"}
            with patch.dict(os.environ,{ENV:json.dumps([grant])}):
                with self.assertRaises(PermissionError):
                    store.resolve(conflict["conflict_id"],review={**review,"candidate_sha256":"0"*64},
                                  headers={"Authorization":"Bearer "+token})
                resolved=store.resolve(conflict["conflict_id"],review=review,headers={"Authorization":"Bearer "+token})["conflict"]
            self.assertEqual(resolved["status"],"resolved")
            self.assertFalse(resolved["resolution"]["source_truth_verified"])
            cycle["cycle_id"] = "b"
            cycle["logic"]["trace"] = [{"rule_id": "r2", "proposed": {"queue": 99}}]
            reopened = store.analyze(cycle)["conflicts"][0]
            self.assertEqual(reopened["status"], "open")
            self.assertIsNone(reopened["resolution"])
            self.assertEqual(len(reopened["candidates"]), 4)
            self.assertFalse(reopened["authority_review"]["grants_authority"])
