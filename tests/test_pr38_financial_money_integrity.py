"""Synthetic minor-unit and persisted-source integrity; no payments."""
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from services.financial.msc_financial_store import FinancialStore

class MoneyIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=FinancialStore(Path(self.temp.name)/"money.sqlite3")
        self.a=self.store.create_account(person_id="fixture",name="Account A",account_type="cash",currency="USD")
        self.b=self.store.create_account(person_id="fixture",name="Account B",account_type="cash",currency="USD")
        self.seq=0
    def txn(self,amount,ref=None,account=None,**kw):
        self.seq+=1
        return self.store.add_transaction(account_id=(account or self.a)["account_id"],amount_minor=amount,
            currency="USD",occurred_at="2027-01-01T12:00Z",description="Fixture record",
            transaction_type="purchase",source_kind="fixture",source_ref=ref or f"fixture:{self.seq}",**kw)
    def balance(self,amount,ref,account=None):
        return self.store.add_balance_snapshot(account_id=(account or self.a)["account_id"],balance_minor=amount,
            currency="USD",observed_at="2027-01-01T12:00Z",source_kind="fixture",source_ref=ref)
    def test_exact_integer_amount_and_storage_bounds(self):
        for val in (-2**63,0,2**63-1,"-17"):
            self.assertEqual(self.txn(val)["amount_minor"],int(val))
        for val in (True,12.0,Decimal("1.2"),2**63,-2**63-1,"1.2"):
            with self.subTest(value=repr(val)),self.assertRaises(ValueError):
                self.txn(val)
    def test_replayed_transaction_conflicting_amount_held(self):
        first=self.txn(-120,"same")
        self.assertEqual(self.txn(-120,"same")["transaction_id"],first["transaction_id"])
        with self.assertRaises(ValueError):
            self.txn(-121,"same")
    def test_replay_does_not_move_receipt_between_accounts(self):
        self.txn(-120,"same")
        with self.assertRaises(ValueError):
            self.txn(-120,"same",account=self.b)
    def test_balance_replay_and_conflicts(self):
        first=self.balance(100,"bal")
        self.assertEqual(self.balance(100,"bal")["snapshot_id"],first["snapshot_id"])
        with self.assertRaises(ValueError):
            self.balance(200,"bal")
        with self.assertRaises(ValueError):
            self.balance(100,"bal",account=self.b)
    def test_concurrent_exact_transaction_replays_one_identity(self):
        with ThreadPoolExecutor(max_workers=2) as ex:
            rows=list(ex.map(lambda _:self.txn(-120,"concurrent"),range(2)))
        self.assertEqual(rows[0]["transaction_id"],rows[1]["transaction_id"])
    def test_corrected_source_not_reintroduced(self):
        first=self.txn(-120,"original")
        changed=self.txn(-100,"corrected",supersedes_id=first["transaction_id"])
        same=self.txn(-100,"corrected",supersedes_id=first["transaction_id"])
        self.assertEqual(same["transaction_id"],changed["transaction_id"])
        with self.assertRaises(ValueError):
            self.txn(-120,"original")

if __name__=="__main__":
    unittest.main()
