"""Synthetic transaction, identity and lease fixtures for PR36-101–120."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_handoff_contract import (install_intent_outbox,validate_receipt,
    configured_contract,validate_capability,identity,SCHEMA,RECEIPT_SCHEMA,census)
from msc_ingest_delivery_recovery import (install,reserve,heartbeat,begin_send,finish,
    expire_operations,sha,MAX_DESTINATION_IN_FLIGHT)


class HandoffContractTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:")
        self.c.row_factory=sqlite3.Row
        self.addCleanup(self.c.close)
        self.c.executescript("""
            CREATE TABLE artifacts(id TEXT PRIMARY KEY,job_id TEXT);
            CREATE TABLE artifact_decisions(seq INTEGER PRIMARY KEY,decision_id TEXT,artifact_id TEXT,job_id TEXT,action TEXT,created_at TEXT);
            CREATE TABLE delivery_attempts(job_id TEXT,artifact_id TEXT,decision_id TEXT);
        """)
        install_intent_outbox(self.c)
        install(self.c)
        self.now=datetime(2026,1,1,tzinfo=timezone.utc)

    def approval(self,key):
        self.c.execute("INSERT INTO artifacts VALUES(?,'job')",(key,))
        self.c.execute("INSERT INTO artifact_decisions(decision_id,artifact_id,job_id,action,created_at) VALUES(?,?,'job','APPROVE',?)",
            ("decision-"+key,key,self.now.isoformat()))

    def claim(self,key,dest="dest",now=None):
        return reserve(self.c,key=key,artifact_id=key,decision_id="decision-"+key,
            envelope_hash="env-"+key,payload_hash="payload-"+key,dest=dest,now=now or self.now)

    def test_intent_atomic_rollback_and_state_guard(self):
        self.c.execute("BEGIN")
        self.approval("a")
        self.assertEqual(self.c.execute("SELECT state FROM ingest_handoff_intent").fetchone()[0],"pending")
        self.c.rollback()
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM ingest_handoff_intent").fetchone()[0],0)
        self.approval("b")
        item=self.claim("b")
        self.assertEqual(self.c.execute("SELECT state FROM ingest_handoff_intent").fetchone()[0],"in_flight")
        self.assertTrue(begin_send(self.c,"b",item["token"],now=self.now))
        finish(self.c,"b",item["token"],code="delivered",receipt_id="receipt",now=self.now)
        self.assertEqual(self.c.execute("SELECT state FROM ingest_handoff_intent").fetchone()[0],"delivered")
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.execute("UPDATE ingest_delivery_operation SET state='retry_wait' WHERE operation_key='b'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.execute("UPDATE ingest_delivery_operation SET receipt_id='other' WHERE operation_key='b'")

    def test_receipt_identity_and_scope(self):
        payload={"idempotency_key":"key","adapter_id":"adapter","promotion":{"job_id":"job","artifact_id":"a","approval":{"decision_id":"d"}},"content":{"sha256":"content"}}
        expected=identity(payload,sha(payload))
        receipt={"schema":RECEIPT_SCHEMA,"ok":True,"mode":"HANDOFF_ONLY","authoritative_write_performed":False,"receipt_id":"receipt",**expected}
        self.assertEqual(validate_receipt(receipt,expected),"receipt")
        for key in expected:
            with self.subTest(key=key),self.assertRaises(ValueError):
                validate_receipt({**receipt,key:"wrong"},expected)
        with self.assertRaises(ValueError):
            validate_receipt({**receipt,"authoritative_write_performed":True},expected)

    def test_config_and_capability_fail_closed(self):
        endpoint="https://fixture.example/ingest"
        config={"adapter":{"endpoint":endpoint,"capability_url":"https://fixture.example/capability","token_env":"MSC_INGEST_DESTINATION_TOKEN_FIXTURE"}}
        with patch.dict(os.environ,{"MSC_INGEST_HANDOFF_CONTRACTS":json.dumps(config),"MSC_INGEST_DESTINATION_TOKEN_FIXTURE":""}):
            with self.assertRaisesRegex(ValueError,"destination_auth_not_configured"):
                configured_contract("adapter",endpoint)
            os.environ["MSC_INGEST_DESTINATION_TOKEN_FIXTURE"]="x"*32
            _,headers=configured_contract("adapter",endpoint)
            self.assertEqual(headers["Authorization"],"Bearer "+"x"*32)
            with self.assertRaises(ValueError):
                configured_contract("adapter","https://other.example/ingest")
        capability={"schema":SCHEMA,"adapter_id":"adapter","authenticated":True,"mode":"HANDOFF_ONLY",
                    "receipt_schema":RECEIPT_SCHEMA,"atomic_idempotency":True,"authoritative_write_permitted":False}
        validate_capability(capability,"adapter")
        with self.assertRaises(ValueError):
            validate_capability({**capability,"atomic_idempotency":False},"adapter")

    def test_heartbeat_expiry_and_fencing(self):
        self.approval("a")
        item=self.claim("a")
        for seconds in (60,110,160):
            self.assertTrue(heartbeat(self.c,"a",item["token"],now=self.now+timedelta(seconds=seconds)))
        expired=self.now+timedelta(seconds=181)
        self.assertFalse(heartbeat(self.c,"a",item["token"],now=expired))
        self.assertEqual(expire_operations(self.c,now=expired),1)
        new=self.claim("a",now=expired)
        self.assertNotEqual(new["token"],item["token"])
        self.assertFalse(begin_send(self.c,"a",item["token"],now=expired))
        self.assertTrue(begin_send(self.c,"a",new["token"],now=expired))
        self.assertFalse(heartbeat(self.c,"a",new["token"],now=expired))
        late=expired+timedelta(seconds=91)
        self.assertEqual(finish(self.c,"a",new["token"],code="delivered",receipt_id="late",now=late)["state"],"ignored")
        expire_operations(self.c,now=late)
        self.assertEqual(self.claim("a",now=late)["state"],"held")

    def test_backpressure_and_retry_budget(self):
        for i in range(MAX_DESTINATION_IN_FLIGHT):
            self.approval(str(i))
            self.assertEqual(self.claim(str(i))["state"],"claimed")
        self.approval("overflow")
        self.assertEqual(self.claim("overflow")["reason"],"destination_capacity_reached")
        self.approval("healthy")
        self.assertEqual(self.claim("healthy","other")["state"],"claimed")
        self.assertEqual(census(self.c,"job",as_of=self.now+timedelta(seconds=30))["operations"],MAX_DESTINATION_IN_FLIGHT+1)
        # Repeated crash before send consumes finite budget, not new operation keys.
        self.approval("budget")
        moment=self.now
        for _ in range(5):
            self.assertEqual(self.claim("budget","budget-dest",now=moment)["state"],"claimed")
            moment+=timedelta(seconds=91)
            expire_operations(self.c,now=moment)
        self.assertEqual(self.claim("budget","budget-dest",now=moment)["state"],"held")
        self.assertEqual(self.c.execute("SELECT attempts FROM ingest_delivery_operation WHERE operation_key='budget'").fetchone()[0],5)


if __name__=="__main__":
    unittest.main()
