import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import server_runtime
from services.financial.msc_financial_store import FinancialStore
from services.identity.msc_identity_store import HumanIdentityStore


class FinancialRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_financial = server_runtime.FINANCIAL_STORE
        cls.original_identity = server_runtime.IDENTITY_STORE
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_runtime.H)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.host, cls.port = cls.server.server_address

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        server_runtime.FINANCIAL_STORE = cls.original_financial
        server_runtime.IDENTITY_STORE = cls.original_identity
        cls.temp.cleanup()

    def setUp(self):
        server_runtime.FINANCIAL_STORE = FinancialStore(
            Path(self.temp.name) / f"{self._testMethodName}-financial.sqlite3"
        )
        server_runtime.IDENTITY_STORE = HumanIdentityStore(
            Path(self.temp.name) / f"{self._testMethodName}-identity.sqlite3"
        )
        server_runtime.IDENTITY_STORE.create_person(
            "Owner Example",
            "self",
            person_id="person-owner",
        )

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        raw = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"} if raw is not None else {}
        conn.request(method, path, body=raw, headers=headers)
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8") or "{}")
        conn.close()
        return response.status, payload

    def test_financial_runtime_records_sourced_facts_without_money_actions(self):
        status, institution = self.request(
            "POST",
            "/api/financial/institutions",
            {
                "name": "Example Credit Union",
                "institution_type": "credit_union",
            },
        )
        self.assertEqual(status, 201)

        status, account = self.request(
            "POST",
            "/api/financial/accounts",
            {
                "person_id": "person-owner",
                "name": "Primary Checking",
                "account_type": "checking",
                "currency": "USD",
                "institution_id": institution["institution"]["institution_id"],
            },
        )
        self.assertEqual(status, 201)
        account_id = account["account"]["account_id"]

        status, transaction = self.request(
            "POST",
            "/api/financial/transactions",
            {
                "account_id": account_id,
                "occurred_at": "2026-09-27T08:30:00-05:00",
                "amount_minor": -4250,
                "currency": "USD",
                "description": "Groceries",
                "transaction_type": "purchase",
                "source_kind": "ingest_artifact",
                "source_ref": "art-finance:txn:1",
                "source_sha256": "a" * 64,
                "confidence": 0.97,
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(transaction["transaction"]["amount_minor"], -4250)

        status, balance = self.request(
            "POST",
            "/api/financial/balances",
            {
                "account_id": account_id,
                "balance_minor": 123456,
                "available_minor": 120000,
                "currency": "USD",
                "observed_at": "2026-09-27T09:00:00-05:00",
                "source_kind": "ingest_artifact",
                "source_ref": "art-finance:balance:1",
            },
        )
        self.assertEqual(status, 201)

        status, obligation = self.request(
            "POST",
            "/api/financial/obligations",
            {
                "person_id": "person-owner",
                "account_id": account_id,
                "payee": "Internet Provider",
                "obligation_type": "subscription",
                "amount_minor": 7999,
                "currency": "USD",
                "cadence": "monthly",
                "next_due_at": "2026-10-05",
                "source_kind": "ingest_artifact",
                "source_ref": "art-finance:obligation:1",
            },
        )
        self.assertEqual(status, 201)

        status, state = self.request(
            "GET",
            "/api/financial/state?person_id=person-owner&limit=50",
        )
        self.assertEqual(status, 200)
        self.assertEqual(state["schema"], "MSC-FINANCIAL-NODE-1.0")
        self.assertEqual(state["summary"]["accounts"], 1)
        self.assertEqual(state["summary"]["transactions"], 1)
        self.assertEqual(state["summary"]["active_obligations"], 1)
        self.assertEqual(
            state["accounts"][0]["latest_balance"]["balance_minor"],
            123456,
        )
        self.assertEqual(
            state["transactions"][0]["source_ref"],
            "art-finance:txn:1",
        )
        self.assertFalse(state["policy"]["automatic_bank_actions"])
        self.assertFalse(state["policy"]["automatic_payment_actions"])

    def test_financial_runtime_requires_canonical_identity_and_integer_money(self):
        status, missing_person = self.request(
            "POST",
            "/api/financial/accounts",
            {
                "person_id": "person-does-not-exist",
                "name": "Should fail",
                "account_type": "checking",
                "currency": "USD",
            },
        )
        self.assertEqual(status, 404)
        self.assertEqual(
            missing_person["error"],
            "financial_identity_or_entity_not_found",
        )

        account = server_runtime.FINANCIAL_STORE.create_account(
            person_id="person-owner",
            name="Cash",
            account_type="cash",
            currency="USD",
        )
        status, bad_amount = self.request(
            "POST",
            "/api/financial/transactions",
            {
                "account_id": account["account_id"],
                "occurred_at": "2026-09-27T08:30:00-05:00",
                "amount_minor": 12.34,
                "currency": "USD",
                "description": "float should fail",
                "transaction_type": "purchase",
                "source_kind": "manual",
                "source_ref": "bad-float",
            },
        )
        self.assertEqual(status, 400)
        self.assertEqual(bad_amount["error"], "invalid_financial_request")


if __name__ == "__main__":
    unittest.main()
