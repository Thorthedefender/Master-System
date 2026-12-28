"""Synthetic restart, authorization, migration and fault fixtures."""
import hashlib
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_recovery_control import install,authorize_action,next_recovery_page,telemetry,legacy_block_summary,active_gate
from msc_ingest_review_control import authorize_job
from msc_ingest_delivery_recovery import install as install_delivery,reserve,finish,stamp,begin_send
from msc_ingest_integrity import inspect_source,SourceIntegrityError
from msc_ingest_block_recovery import install_block_receipts


def make_schema(c):
    c.executescript("""
        CREATE TABLE jobs(id TEXT PRIMARY KEY,status TEXT);
        CREATE TABLE artifacts(id TEXT PRIMARY KEY,job_id TEXT,status TEXT,disposition TEXT);
        CREATE INDEX idx_fixture_artifact_job ON artifacts(job_id,id);
        CREATE TABLE artifact_workflow(artifact_id TEXT PRIMARY KEY,stage TEXT,work_state TEXT);
        CREATE TABLE artifact_decisions(seq INTEGER PRIMARY KEY,artifact_id TEXT,decision_id TEXT);
        CREATE INDEX idx_fixture_decisions ON artifact_decisions(artifact_id,seq DESC);
        CREATE TABLE projection_outbox(job_id TEXT PRIMARY KEY,status TEXT,attempts INTEGER,max_attempts INTEGER,last_error TEXT);
    """)
    install_block_receipts(c)
    install(c)
    install_delivery(c)


def seed(c,job,ident,*,state="retry_wait",status="APPROVED"):
    c.execute("INSERT OR IGNORE INTO jobs VALUES(?,'STAGED')",(job,))
    c.execute("INSERT INTO artifacts VALUES(?,?,?,'APPROVED_FOR_DOWNSTREAM_IMPORT')",(ident,job,status))
    c.execute("INSERT INTO artifact_workflow VALUES(?,'ready_for_projection','active')",(ident,))
    c.execute("INSERT INTO artifact_decisions(artifact_id,decision_id) VALUES(?,'decision')",(ident,))
    c.execute("""INSERT INTO ingest_delivery_operation VALUES(?,?, 'decision','env','payload','destination',?,1,
        '2026-01-01T00:00:00+00:00',NULL,NULL,'connect_refused',NULL)""",(ident,ident,state))
    c.execute("INSERT INTO ingest_delivery_operation_event(operation_key,attempt_no,state,reason_code,created_at) VALUES(?,1,?,'connect_refused','2026-01-01T00:00:00+00:00')",(ident,state))


class RecoveryControlTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path=Path(td.name)/"fixture.sqlite3"
        with self.connect() as c:
            make_schema(c)

    def connect(self):
        c=sqlite3.connect(self.path)
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return c

    def test_permissions_are_independent(self):
        token="fixture-token-"+"x"*32
        with patch.dict(os.environ,{"MSC_INGEST_BATCH_REVIEW_TOKEN":token,
                "MSC_INGEST_BATCH_REVIEW_JOB_IDS":"j","MSC_INGEST_RECOVERY_ACTIONS":"retry"},clear=False):
            authorize_action("Bearer "+token,"j","retry",authorize_job)
            for action in ("hold","dismiss","release"):
                with self.assertRaises(PermissionError):
                    authorize_action("Bearer "+token,"j",action,authorize_job)
            with self.assertRaises(PermissionError):
                authorize_action("Bearer "+token,"other","retry",authorize_job)
            with self.assertRaises(PermissionError):
                authorize_action("Bearer wrong","j","retry",authorize_job)
        for allowed in ("hold","dismiss","release"):
            with patch.dict(os.environ,{"MSC_INGEST_BATCH_REVIEW_TOKEN":token,
                    "MSC_INGEST_BATCH_REVIEW_JOB_IDS":"j","MSC_INGEST_RECOVERY_ACTIONS":allowed},clear=False):
                authorize_action("Bearer "+token,"j",allowed,authorize_job)
                with self.assertRaises(PermissionError):
                    authorize_action("Bearer "+token,"j","retry",authorize_job)

    def test_fair_cursor_survives_restart_and_excludes_terminal(self):
        with self.connect() as c:
            for i in range(100):
                seed(c,"a",f"a{i:03d}")
            seed(c,"b","b0")
            seed(c,"c","c0",state="uncertain")
            seed(c,"d","d0",status="REJECTED")
            seed(c,"e","e0")
            c.execute("INSERT INTO ingest_operator_hold VALUES('e0','owner_hold','2026-01-01')")
            self.assertFalse(active_gate(c,"e0"))
            page=next_recovery_page(c,limit=1,as_of="2026-01-02T00:00:00+00:00")
            self.assertEqual([x["job_id"] for x in page],["a"])
        with self.connect() as c:
            install(c)
            page=next_recovery_page(c,limit=1,as_of="2026-01-02T00:00:00+00:00")
            self.assertEqual([x["job_id"] for x in page],["b"])
            for _ in range(3):
                self.assertEqual(next_recovery_page(c,limit=1,as_of="2026-01-02T00:00:00+00:00"),[])
            self.assertEqual(next_recovery_page(c,limit=1,as_of="2026-01-02T00:00:00+00:00")[0]["job_id"],"a")
            report=telemetry(c,"a",as_of="2026-01-02T00:00:00+00:00")
            self.assertEqual(report["adapter_operations"],100)
            self.assertEqual(report["adapter_attempt_reservations"],100)
            self.assertEqual(report["adapter_groups"][0]["oldest_operation_age_seconds"],86400)

    def test_legacy_unknown_and_history_preserved_across_two_installs(self):
        with self.connect() as c:
            c.execute("INSERT INTO jobs VALUES('j','STAGED')")
            c.execute("INSERT INTO artifacts VALUES('legacy','j','APPROVED','APPROVED_FOR_DOWNSTREAM_IMPORT')")
            c.execute("INSERT INTO artifact_workflow VALUES('legacy','projection_blocked','blocked')")
            c.execute("DELETE FROM ingest_block_receipt WHERE artifact_id='legacy'")
            c.execute("INSERT INTO artifacts VALUES('known','j','STAGED','QUARANTINE')")
            c.execute("INSERT INTO artifact_workflow VALUES('known','blocked','blocked')")
            c.execute("UPDATE artifacts SET status='REJECTED',disposition='REJECTED' WHERE id='known'")
        for _ in range(2):
            with self.connect() as c:
                install(c)
                self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])
                self.assertEqual(c.execute("SELECT stage FROM artifact_workflow WHERE artifact_id='legacy'").fetchone()[0],"projection_blocked")
                self.assertEqual(legacy_block_summary(c)["unknown_receipt_count"],1)
                self.assertGreaterEqual(c.execute("SELECT COUNT(*) FROM ingest_block_receipt_history WHERE artifact_id='known'").fetchone()[0],1)
                self.assertFalse(legacy_block_summary(c)["legacy_automatic_retry_permitted"])

    def test_network_crash_and_storage_fault(self):
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        with self.connect() as c:
            seed(c,"j","a")
            lease=reserve(c,key="a",artifact_id="a",decision_id="decision",envelope_hash="env",
                          payload_hash="payload",dest="destination",now=now)
            self.assertEqual(lease["state"],"claimed")
            self.assertTrue(begin_send(c,"a",lease["token"],now=now))
        with self.connect() as c:
            result=reserve(c,key="a",artifact_id="a",decision_id="decision",envelope_hash="env",
                           payload_hash="payload",dest="destination",now=now+timedelta(seconds=121))
            self.assertEqual(result["reason"],"receipt_reconciliation_required")
            self.assertEqual(next_recovery_page(c,limit=10,as_of=stamp(now+timedelta(days=1))),[])
        path=self.path.parent/"missing"
        with self.assertRaisesRegex(SourceIntegrityError,"staged_file_missing"):
            inspect_source(path,hashlib.sha256(b"source").hexdigest())
        self.assertFalse(path.exists())
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(SourceIntegrityError,"source_checksum_mismatch"):
            inspect_source(path,hashlib.sha256(b"source!").hexdigest())


if __name__=="__main__":
    unittest.main()
