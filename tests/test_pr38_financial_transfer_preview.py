import tempfile
import unittest
from pathlib import Path
from services.financial.msc_financial_store import FinancialStore

class TransferPreviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=FinancialStore(Path(tmp.name)/"fixture.sqlite3")
        self.a=self.store.create_account(person_id="fixture",name="One",account_type="cash",currency="USD")
        self.b=self.store.create_account(person_id="fixture",name="Two",account_type="cash",currency="USD")
        self.seq=0
    def record(self,account,amount,date="2027-01-01",kind="transfer",status="posted"):
        self.seq+=1
        return self.store.add_transaction(account_id=account["account_id"], amount_minor=amount,
            currency=account["currency"],occurred_at=date,description="Synthetic",transaction_type=kind,
            status=status,source_kind="fixture",source_ref=f"receipt:{self.seq}")
    def preview(self,a,b,person="fixture"):
        return self.store.preview_transfer_pair(person_id=person,debit_transaction_id=a["transaction_id"],credit_transaction_id=b["transaction_id"])
    def test_exact_pair_review_only_no_writes(self):
        a,b=self.record(self.a,-12),self.record(self.b,12,"2027-01-02")
        before=self.store.list_transactions(person_id="fixture")
        result=self.preview(a,b)
        self.assertEqual(result["status"],"ready_for_review")
        self.assertFalse(result["payment_performed"])
        self.assertEqual(self.store.list_transactions(person_id="fixture"),before)
        self.assertEqual(self.preview(a,b)["review_sha256"],result["review_sha256"])
    def test_partial_and_nontransfer_held(self):
        a=self.record(self.a,-12)
        self.assertEqual(self.preview(a,self.record(self.b,11))["reason"],"partial_or_conflicting_amount")
        self.assertEqual(self.preview(a,self.record(self.b,12,kind="income"))["status"],"held")
    def test_currency_date_and_account_bounds(self):
        a=self.record(self.a,-12)
        self.assertEqual(self.preview(a,self.record(self.a,12))["reason"],"distinct_accounts_required")
        self.assertEqual(self.preview(a,self.record(self.b,12,"2027-02-01"))["reason"],"outside_review_date_window")
        self.assertEqual(self.preview(a,self.record(self.b,12,"unknown"))["reason"],"transaction_date_unavailable")
        other=self.store.create_account(person_id="fixture",name="EUR fixture",account_type="cash",currency="EUR")
        self.assertEqual(self.preview(a,self.record(other,12))["reason"],"currency_conversion_not_proven")
    def test_unposted_or_unavailable_records_held(self):
        a,b=self.record(self.a,-12),self.record(self.b,12,status="pending")
        self.assertEqual(self.preview(a,b)["status"],"held")
        with self.assertRaises(KeyError):
            self.preview(a,b,person="unavailable-fixture")

if __name__=="__main__":
    unittest.main()
