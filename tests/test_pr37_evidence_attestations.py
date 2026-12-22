import hashlib
import hmac
import json
import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from services.fabric import msc_evidence_attestations as attest
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest

class EvidenceAttestationTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,1,1,tzinfo=timezone.utc)
        self.exp=(self.now+timedelta(minutes=5)).isoformat()
        self.rev={"scope_admitted":True,"revision_sha256":"a"*64,"scope_sha256":"b"*64}
        self.cycle={"cycle_id":"cycle","evidence":{"source_dependencies":{"dependencies":[
            {"lane":"memory","reference":"one","projection_sha256":"c"*64},
            {"lane":"association","reference":"one","projection_sha256":"d"*64},
            {"lane":"world","reference":"two","projection_sha256":"e"*64}]}}}
        self.review={"cycle_id":"cycle","revision_sha256":"a"*64,"scope_sha256":"b"*64,
            "operator_review_attested":True,"execution_approval":False,"expires_at":self.exp,"receipt_sha256":"f"*64}
        self.keys=[{"authority":"a","trust_group":"g1","key_hex":"1"*64,"lanes":["memory","association","world"]},
            {"authority":"b","trust_group":"g2","key_hex":"2"*64,"lanes":["memory","association","world"]},
            {"authority":"c","trust_group":"g1","key_hex":"3"*64,"lanes":["memory","association","world"]}]
        for name,value in (("verify_cycle_plan_revision",self.rev),("verify_cycle_sufficiency",{"receipt_sha256":"9"*64,"threshold":{"minimum_authenticated_sources":2}})):
            p=patch.object(attest,name,return_value=value);p.start();self.addCleanup(p.stop)
    def signed(self,authority,index):
        row=self.cycle["evidence"]["source_dependencies"]["dependencies"][index]
        m={"schema":attest.SCHEMA,"authority":authority,"cycle_id":"cycle","revision_sha256":"a"*64,
            "scope_sha256":"b"*64,"lane":row["lane"],"reference_sha256":digest(row["reference"]),
            "projection_sha256":row["projection_sha256"],"expires_at":self.exp}
        key=next(k["key_hex"] for k in self.keys if k["authority"]==authority)
        return {**m,"signature":hmac.new(bytes.fromhex(key),canonical(m),hashlib.sha256).hexdigest()}
    def inspect(self,rows):
        return attest.inspect(self.cycle,self.review,rows,self.now,environ={attest.ENV:json.dumps(self.keys)})
    def test_disjoint_groups_and_source_ids_required(self):
        self.assertEqual(self.inspect([self.signed("a",0),self.signed("b",1)])["configured_disjoint_corroboration_count"],1)
        self.assertEqual(self.inspect([self.signed("a",0),self.signed("c",2)])["configured_disjoint_corroboration_count"],1)
        result=self.inspect([self.signed("a",0),self.signed("b",2)])
        self.assertTrue(result["configured_threshold_met"])
        self.assertTrue(result["candidate_hold_unchanged"])
        self.assertFalse(result["source_truth_verified"])
    def test_forged_or_rebound_attestation_denied(self):
        row=self.signed("a",0)
        for changed in ({**row,"signature":"0"*64},{**row,"scope_sha256":"0"*64},{**row,"projection_sha256":"0"*64}):
            with self.assertRaises(PermissionError):self.inspect([changed])
        with self.assertRaises(ValueError):self.inspect([row,row])
    def test_revoked_authority_denied(self):
        row=self.signed("a",0)
        self.keys=self.keys[1:]
        with self.assertRaises(PermissionError):self.inspect([row])

    def test_two_native_references_with_same_declared_origin_count_once(self):
        self.cycle["context_manifest"]={"items":[
            {"lane":"memory","reference":"one","observed_projection_sha256":"c"*64,
             "origin":"ingest_artifact","source_reference_sha256":"9"*64},
            {"lane":"world_entity","reference":"two","observed_projection_sha256":"e"*64,
             "origin":"ingest_artifact","source_reference_sha256":"9"*64}]}
        result=self.inspect([self.signed("a",0),self.signed("b",2)])
        self.assertEqual(result["configured_disjoint_corroboration_count"],1)
        self.assertFalse(result["configured_threshold_met"])
