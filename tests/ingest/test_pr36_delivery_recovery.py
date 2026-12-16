"""Clock-controlled circuit and exact-operation tests; no production state."""
import sqlite3
import sys
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_delivery_recovery import (
    install,reserve,finish,reconcile_receipt,retry_after,http_failure,
    request_json,DeliveryFailure,begin_send,
)


class DeliveryRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:")
        self.c.row_factory=sqlite3.Row
        self.addCleanup(self.c.close)
        install(self.c)
        self.now=datetime(2026,1,1,tzinfo=timezone.utc)

    def claim(self,key,dest="a",now=None,payload=None):
        return reserve(self.c,key=key,artifact_id=key,decision_id="decision",envelope_hash="envelope",
            payload_hash=payload or key,dest=dest,now=now or self.now)

    def complete(self,key,item,code,receipt=None,delay=None,now=None):
        begin_send(self.c,key,item["token"],now=now or self.now)
        return finish(self.c,key,item["token"],code=code,receipt_id=receipt,delay=delay,now=now or self.now)

    def test_circuit_isolation_and_half_open_lease(self):
        for i in range(3):
            key=str(i)
            self.complete(key,self.claim(key),"connect_refused")
        self.assertEqual(self.claim("blocked")["reason"],"destination_circuit_open")
        self.assertEqual(self.claim("healthy","b")["state"],"claimed")
        later=self.now+timedelta(seconds=61)
        probe=self.claim("probe",now=later)
        self.assertTrue(probe["half_open"])
        self.assertEqual(self.claim("other",now=later)["state"],"deferred")
        self.complete("probe",probe,"delivered","receipt",now=later)
        self.assertEqual(self.claim("after",now=later)["state"],"claimed")

    def test_retry_after_and_classification(self):
        self.assertEqual(retry_after("999999",self.now),3600)
        self.assertEqual(retry_after("Thu, 01 Jan 2026 00:01:00 GMT",self.now),60)
        self.assertIsNone(retry_after("invalid",self.now))
        self.assertEqual(http_failure(403)[0],"unauthorized")
        self.assertEqual(http_failure(422)[0],"invalid_request")
        self.assertEqual(http_failure(503)[0],"http_503")
        first=self.claim("throttled")
        result=self.complete("throttled",first,"http_429",delay=90)
        self.assertEqual(datetime.fromisoformat(result["due_at"]),self.now+timedelta(seconds=90))
        self.assertEqual(self.claim("throttled")["state"],"deferred")

    def test_checksum_conflict_and_uncertain_receipt(self):
        first=self.claim("one")
        self.assertEqual(self.claim("one",payload="changed")["reason"],"operation_checksum_conflict")
        self.complete("one",first,"receipt_timeout")
        self.assertEqual(self.claim("one")["state"],"held")
        with self.assertRaises(ValueError):
            reconcile_receipt(self.c,"one","one",{"status":"absent","idempotency_key":"one","payload_sha256":"one"})
        with self.assertRaises(ValueError):
            reconcile_receipt(self.c,"one","one",{"status":"delivered","idempotency_key":"one","payload_sha256":"wrong","receipt_id":"receipt"})
        result=reconcile_receipt(self.c,"one","one",{"status":"delivered","idempotency_key":"one","payload_sha256":"one","receipt_id":"receipt"})
        self.assertEqual(result["state"],"delivered")
        self.assertEqual(self.claim("one")["receipt_id"],"receipt")

    def test_gateway_retry_requires_atomic_contract_and_budget(self):
        first=self.claim("one")
        self.complete("one",first,"http_503")
        result=reconcile_receipt(self.c,"one","one",{"status":"absent","idempotency_key":"one","payload_sha256":"one","atomic_same_key_retry_safe":True})
        self.assertEqual(result["state"],"retry_wait")
        self.assertEqual(self.claim("one")["state"],"deferred")
        later=self.now+timedelta(seconds=5)
        self.assertEqual(self.claim("one",now=later)["attempts"],2)

    def test_transport_timeout_phase(self):
        with patch("msc_ingest_delivery_recovery.http.client.HTTPConnection") as cls:
            conn=cls.return_value
            conn.connect.side_effect=TimeoutError()
            with self.assertRaisesRegex(DeliveryFailure,"connect_timeout"):
                request_json("http://fixture/ingest",{},1)
            conn.connect.side_effect=None
            conn.request.side_effect=TimeoutError()
            with self.assertRaisesRegex(DeliveryFailure,"upload_timeout"):
                request_json("http://fixture/ingest",{},1)
            conn.request.side_effect=None
            conn.getresponse.side_effect=TimeoutError()
            with self.assertRaisesRegex(DeliveryFailure,"receipt_timeout"):
                request_json("http://fixture/ingest",{},1)

    def test_expired_dispatched_operation_never_blindly_retries(self):
        first=self.claim("one")
        self.assertTrue(begin_send(self.c,"one",first["token"],now=self.now))
        later=self.now+timedelta(seconds=121)
        self.assertEqual(self.claim("one",now=later)["reason"],"receipt_reconciliation_required")
        self.assertEqual(self.complete("one",first,"delivered","late",now=later)["state"],"ignored")


if __name__=="__main__":
    unittest.main()
