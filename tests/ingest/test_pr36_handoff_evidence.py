"""Clock, credential, cancellation, upgrade and acknowledgement fault fixtures."""
import hashlib
import hmac
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_handoff_contract import (
    install_intent_outbox,install_receipt_evidence,accept_evidence,receipt_scan,invariant_audit,
    receipt_authenticity,configured_contract,credential_snapshot,credential_rearm,cancel_handoff,
    replay_snapshot,authorize_replay,canonical_digest,record_diagnostic,RECEIPT_SCHEMA)
from msc_ingest_delivery_recovery import install,reserve,begin_send,finish,expire_operations,reconcile_receipt,stamp


class HandoffEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"fixture.sqlite3"
        self.now=datetime(2026,1,1,tzinfo=timezone.utc)
        with self.connect() as c:
            c.executescript("""
                CREATE TABLE jobs(id TEXT PRIMARY KEY,status TEXT);
                INSERT INTO jobs VALUES('job','STAGED');
                CREATE TABLE artifacts(id TEXT PRIMARY KEY,job_id TEXT,status TEXT,disposition TEXT,updated_at TEXT);
                CREATE TABLE artifact_decisions(seq INTEGER PRIMARY KEY,decision_id TEXT,artifact_id TEXT,job_id TEXT,action TEXT,created_at TEXT);
                CREATE TABLE artifact_workflow(artifact_id TEXT PRIMARY KEY,work_state TEXT);
                CREATE TABLE ingest_review_revision(artifact_id TEXT PRIMARY KEY,revision INTEGER);
                CREATE TABLE ingest_operator_hold(artifact_id TEXT PRIMARY KEY);
                CREATE TABLE ingest_source_integrity_hold(artifact_id TEXT PRIMARY KEY);
            """)
            install_intent_outbox(c)
            install(c)
            # Legacy delivery is deliberately preserved without new evidence.
            self.approve(c,"legacy")
            c.execute("""INSERT INTO ingest_delivery_operation VALUES('legacy','legacy','d-legacy','env','payload','old',
                'delivered',1,?,NULL,NULL,'delivered','old-receipt')""",(stamp(self.now),))
            install_receipt_evidence(c)

    def connect(self):
        c=sqlite3.connect(self.path)
        c.row_factory=sqlite3.Row
        return c

    def approve(self,c,key):
        c.execute("INSERT INTO artifacts VALUES(?,'job','APPROVED','APPROVED_FOR_DOWNSTREAM_IMPORT',?)",(key,stamp(self.now)))
        c.execute("INSERT INTO artifact_decisions(decision_id,artifact_id,job_id,action,created_at) VALUES(?,?,'job','APPROVE',?)",("d-"+key,key,stamp(self.now)))
        c.execute("INSERT INTO artifact_workflow VALUES(?,'active')",(key,))

    def reserve(self,c,key,now=None,dest="destination"):
        return reserve(c,key=key,artifact_id=key,decision_id="d-"+key,envelope_hash="env",payload_hash="payload-"+key,dest=dest,now=now or self.now)

    def receipt(self,key):
        return {"schema":RECEIPT_SCHEMA,"idempotency_key":key,"payload_sha256":"payload-"+key,"receipt_id":"r-"+key,"status":"delivered"}

    def test_clock_jumps_preserve_due_and_attempts(self):
        with self.connect() as c:
            self.approve(c,"a")
            first=self.reserve(c,"a")
            result=finish(c,"a",first["token"],code="connect_refused",delay=120,now=self.now)
            due=result["due_at"]
        with self.connect() as c:
            for moment in (self.now-timedelta(hours=1),self.now+timedelta(seconds=119)):
                self.assertEqual(self.reserve(c,"a",moment)["reason"],"retry_not_due")
                self.assertEqual(c.execute("SELECT due_at,attempts FROM ingest_delivery_operation WHERE operation_key='a'").fetchone()[:],(due,1))
            self.assertEqual(self.reserve(c,"a",self.now+timedelta(seconds=120))["attempts"],2)

    def test_receipt_commit_rollback_and_restart_reconciliation(self):
        with self.connect() as c:
            self.approve(c,"a")
            item=self.reserve(c,"a")
            self.assertTrue(begin_send(c,"a",item["token"],now=self.now))
        # Simulate crash after positive remote response, before commit.
        with self.assertRaises(RuntimeError):
            with self.connect() as c:
                accept_evidence(c,"a",self.receipt("a"),"verified_https_transport",stamp(self.now))
                finish(c,"a",item["token"],code="delivered",receipt_id="r-a",now=self.now)
                raise RuntimeError("injected failure before commit")
        later=self.now+timedelta(seconds=91)
        with self.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM ingest_handoff_receipt_evidence").fetchone()[0],0)
            expire_operations(c,now=later)
            self.assertEqual(self.reserve(c,"a",later)["state"],"held")
            accept_evidence(c,"a",self.receipt("a"),"verified_https_transport",stamp(later))
            self.assertEqual(reconcile_receipt(c,"a","payload-a",self.receipt("a"),now=later)["state"],"delivered")
            self.assertFalse(accept_evidence(c,"a",self.receipt("a"),"verified_https_transport",stamp(later)))
            self.assertEqual(self.reserve(c,"a",later)["state"],"delivered")
            self.assertEqual(c.execute("SELECT attempts FROM ingest_delivery_operation WHERE operation_key='a'").fetchone()[0],1)

    def test_cancel_before_and_after_send(self):
        with self.connect() as c:
            for key in ("before","after"):
                self.approve(c,key)
                item=self.reserve(c,key)
                if key=="after":
                    self.assertTrue(begin_send(c,key,item["token"],now=self.now))
                result=cancel_handoff(c,"job",key,"d-"+key,0,"cancel-"+key,stamp(self.now))
                self.assertTrue(result["future_sends_blocked"])
                self.assertFalse(begin_send(c,key,item["token"],now=self.now))
                self.assertEqual(self.reserve(c,key)["reason"],"owner_cancelled")
                self.assertTrue(cancel_handoff(c,"job",key,"d-"+key,0,"cancel-"+key,stamp(self.now))["idempotent_replay"])
                if key=="after":
                    self.assertIn("uncertain",result["outcome"])
                    with self.assertRaises(ValueError):
                        reconcile_receipt(c,key,"payload-"+key,{"status":"absent","idempotency_key":key,"payload_sha256":"payload-"+key,"atomic_same_key_retry_safe":True},now=self.now)
                    accept_evidence(c,key,self.receipt(key),"verified_https_transport",stamp(self.now))
                    self.assertEqual(reconcile_receipt(c,key,"payload-"+key,self.receipt(key),now=self.now)["state"],"delivered")

    def test_signed_receipt_and_credential_rotation(self):
        endpoint="http://fixture/ingest"
        config={"adapter":{"endpoint":endpoint,"capability_url":"http://fixture/capability","allow_internal_http":True,
                           "token_env":"MSC_INGEST_DESTINATION_TOKEN_FIXTURE","receipt_key_env":"MSC_INGEST_RECEIPT_KEY_FIXTURE"}}
        with patch.dict(os.environ,{"MSC_INGEST_HANDOFF_CONTRACTS":json.dumps(config),
                "MSC_INGEST_DESTINATION_TOKEN_FIXTURE":"x"*32,"MSC_INGEST_RECEIPT_KEY_FIXTURE":"s"*32}):
            _,old=configured_contract("adapter",endpoint)
            os.environ["MSC_INGEST_DESTINATION_TOKEN_FIXTURE"]="y"*32
            _,new=configured_contract("adapter",endpoint)
            self.assertFalse(hmac.compare_digest(old["Authorization"],"Bearer "+"y"*32))
            self.assertTrue(hmac.compare_digest(new["Authorization"],"Bearer "+"y"*32))
            receipt=self.receipt("a")
            receipt["receipt_signature"]=hmac.new(("s"*32).encode(),json.dumps(receipt,sort_keys=True,separators=(",",":")).encode(),hashlib.sha256).hexdigest()
            self.assertEqual(receipt_authenticity(receipt,"adapter",endpoint),"verified_hmac_sha256")
            with self.assertRaises(ValueError):
                receipt_authenticity({**receipt,"receipt_id":"forged"},"adapter",endpoint)
        with self.connect() as c:
            self.approve(c,"a")
            item=self.reserve(c,"a")
            finish(c,"a",item["token"],code="unauthorized",now=self.now)
            snapshot=credential_snapshot(c,"job","a")
            result=credential_rearm(c,"job","a",snapshot,"credential-1",stamp(self.now))
            self.assertEqual(result["attempts"],1)
            self.assertEqual(result["state"],"retry_wait")
            later=self.now+timedelta(seconds=61)
            self.assertEqual(self.reserve(c,"a",later)["attempts"],2)

    def test_legacy_upgrade_twice_and_bounded_diagnostics(self):
        with self.connect() as c:
            self.approve(c,"pending")
        for _ in range(2):
            with self.connect() as c:
                install_intent_outbox(c)
                install(c)
                install_receipt_evidence(c)
                self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                self.assertEqual(c.execute("SELECT state,receipt_id FROM ingest_delivery_operation WHERE operation_key='legacy'").fetchone()[:],("delivered","old-receipt"))
                self.assertEqual(c.execute("SELECT state FROM ingest_handoff_intent WHERE decision_id='d-pending'").fetchone()[0],"pending")
                self.assertEqual(invariant_audit(c)["anomalies"],1)
                record_diagnostic(c,"unknown",{"receipt_id":"unmatched"},"unknown_receipt_correlation",stamp(self.now))
                self.assertEqual(c.execute("SELECT COUNT(*) FROM ingest_handoff_receipt_diagnostic").fetchone()[0],1)
                self.assertEqual(c.execute("SELECT COUNT(*) FROM ingest_handoff_receipt_evidence").fetchone()[0],0)

    def test_restart_soak_and_partition_isolation(self):
        for i in range(20):
            key=f"fixture-{i:02d}"
            moment=self.now+timedelta(minutes=i*5)
            with self.connect() as c:
                self.approve(c,key)
                item=self.reserve(c,key,moment,dest="paused" if i%2 else "healthy")
                self.assertTrue(begin_send(c,key,item["token"],now=moment))
            with self.connect() as c:
                later=moment+timedelta(seconds=91)
                expire_operations(c,now=later)
                self.assertEqual(self.reserve(c,key,later,dest="paused" if i%2 else "healthy")["state"],"held")
                accept_evidence(c,key,self.receipt(key),"verified_https_transport",stamp(later))
                reconcile_receipt(c,key,"payload-"+key,self.receipt(key),now=later)
        with self.connect() as c:
            result=invariant_audit(c)
            self.assertEqual(result["findings"]["accepted_receipt_match"],20)
            self.assertEqual(result["findings"]["delivered_without_matching_accepted_evidence"],1)
            self.assertEqual(c.execute("SELECT SUM(attempts) FROM ingest_delivery_operation WHERE operation_key<>'legacy'").fetchone()[0],20)
            first=receipt_scan(c,limit=3)
            self.assertEqual(len(first["items"]),3)
            self.assertIsNotNone(first["next_after"])


if __name__=="__main__":
    unittest.main()
