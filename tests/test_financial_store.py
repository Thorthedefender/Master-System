import tempfile
import unittest
from pathlib import Path

from services.financial.msc_financial_store import FinancialStore


class FinancialStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = FinancialStore(Path(self.temp.name) / "financial.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def test_account_transaction_balance_and_provenance_lifecycle(self):
        institution = self.store.create_institution(
            "Example Credit Union",
            "credit_union",
        )
        account = self.store.create_account(
            person_id="person-owner",
            name="Primary Checking",
            account_type="checking",
            currency="USD",
            institution_id=institution["institution_id"],
            external_ref="acct-ending-1234",
        )

        merchant = self.store.upsert_merchant("Corner Market")
        category = self.store.create_category("Groceries")
        transaction = self.store.add_transaction(
            account_id=account["account_id"],
            occurred_at="2026-09-26T18:10:00-05:00",
            posted_at="2026-09-27T00:00:00-05:00",
            amount_minor=-4287,
            currency="USD",
            description="Corner Market",
            merchant_id=merchant["merchant_id"],
            category_id=category["category_id"],
            transaction_type="purchase",
            source_kind="statement_import",
            source_ref="statement-sept:txn:42",
            source_sha256="a" * 64,
            confidence=0.99,
        )
        self.assertEqual(transaction["amount_minor"], -4287)
        self.assertFalse(transaction["deduplicated"])

        duplicate = self.store.add_transaction(
            account_id=account["account_id"],
            occurred_at="2026-09-26T18:10:00-05:00",
            amount_minor=-4287,
            currency="USD",
            description="Corner Market",
            transaction_type="purchase",
            source_kind="statement_import",
            source_ref="statement-sept:txn:42",
        )
        self.assertTrue(duplicate["deduplicated"])
        self.assertEqual(
            duplicate["transaction_id"],
            transaction["transaction_id"],
        )

        balance = self.store.add_balance_snapshot(
            account_id=account["account_id"],
            balance_minor=225340,
            available_minor=220000,
            currency="USD",
            observed_at="2026-09-27T08:00:00-05:00",
            source_kind="statement_import",
            source_ref="statement-sept:closing-balance",
            source_sha256="b" * 64,
        )
        self.assertEqual(balance["balance_minor"], 225340)

        state = self.store.state(person_id="person-owner")
        self.assertEqual(state["summary"]["accounts"], 1)
        self.assertEqual(state["summary"]["transactions"], 1)
        self.assertEqual(
            state["accounts"][0]["latest_balance"]["balance_minor"],
            225340,
        )
        self.assertEqual(
            state["policy"]["money_storage"],
            "integer_minor_units",
        )
        self.assertFalse(state["policy"]["automatic_bank_actions"])

    def test_transaction_correction_supersedes_without_destroying_history(self):
        account = self.store.create_account(
            person_id="person-owner",
            name="Cash",
            account_type="cash",
            currency="USD",
        )
        original = self.store.add_transaction(
            account_id=account["account_id"],
            occurred_at="2026-09-01T12:00:00Z",
            amount_minor=-1000,
            currency="USD",
            description="Historical purchase",
            transaction_type="purchase",
            source_kind="ingest_artifact",
            source_ref="art-fin-1:txn:1",
            confidence=0.7,
        )
        corrected = self.store.add_transaction(
            account_id=account["account_id"],
            occurred_at="2026-09-01T12:00:00Z",
            amount_minor=-1200,
            currency="USD",
            description="Historical purchase corrected",
            transaction_type="purchase",
            source_kind="owner_correction",
            source_ref="correction:art-fin-1:txn:1",
            confidence=1.0,
            supersedes_id=original["transaction_id"],
            actor="person-owner",
        )
        self.assertEqual(corrected["supersedes_id"], original["transaction_id"])

        with self.store.connect() as c:
            old = c.execute(
                "SELECT status,amount_minor FROM transactions WHERE transaction_id=?",
                (original["transaction_id"],),
            ).fetchone()
            event_types = [
                row["event_type"]
                for row in c.execute(
                    "SELECT event_type FROM financial_events ORDER BY seq"
                ).fetchall()
            ]
        self.assertEqual(old["status"], "superseded")
        self.assertEqual(old["amount_minor"], -1000)
        self.assertIn("TRANSACTION_SUPERSEDED", event_types)
        self.assertEqual(
            self.store.list_transactions(person_id="person-owner")[0]["amount_minor"],
            -1200,
        )

    def test_money_and_account_boundaries_fail_closed(self):
        account = self.store.create_account(
            person_id="person-a",
            name="Checking",
            account_type="checking",
            currency="USD",
        )
        with self.assertRaisesRegex(ValueError, "integer minor-unit"):
            self.store.add_transaction(
                account_id=account["account_id"],
                occurred_at="2026-09-01T12:00:00Z",
                amount_minor=12.34,
                currency="USD",
                description="bad floating amount",
                transaction_type="purchase",
                source_kind="manual",
                source_ref="bad-float",
            )
        with self.assertRaisesRegex(ValueError, "match account currency"):
            self.store.add_transaction(
                account_id=account["account_id"],
                occurred_at="2026-09-01T12:00:00Z",
                amount_minor=1234,
                currency="EUR",
                description="wrong currency",
                transaction_type="purchase",
                source_kind="manual",
                source_ref="wrong-currency",
            )
        with self.assertRaisesRegex(ValueError, "different person"):
            self.store.add_obligation(
                person_id="person-b",
                account_id=account["account_id"],
                payee="Utility",
                obligation_type="bill",
                amount_minor=8000,
                currency="USD",
                source_kind="manual",
                source_ref="bill-1",
            )

    def test_obligation_is_sourced_and_person_scoped(self):
        account = self.store.create_account(
            person_id="person-owner",
            name="Checking",
            account_type="checking",
            currency="USD",
        )
        obligation = self.store.add_obligation(
            person_id="person-owner",
            account_id=account["account_id"],
            payee="Internet Provider",
            obligation_type="subscription",
            amount_minor=7999,
            currency="USD",
            cadence="monthly",
            next_due_at="2026-10-05",
            source_kind="ingest_artifact",
            source_ref="art-bill-1",
        )
        self.assertEqual(obligation["person_id"], "person-owner")
        self.assertEqual(obligation["amount_minor"], 7999)
        state = self.store.state(person_id="person-owner")
        self.assertEqual(state["summary"]["active_obligations"], 1)


if __name__ == "__main__":
    unittest.main()
