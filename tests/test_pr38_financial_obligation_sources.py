"""Synthetic obligation recording; no real payments or scheduling."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from services.financial.msc_financial_store import FinancialStore

class ObligationSourceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=FinancialStore(Path(tmp.name)/"fixture.sqlite3")
        self.account=self.store.create_account(person_id="fixture",name="Cash",account_type="cash",currency="USD")
        self.values=dict(person_id="fixture",account_id=self.account["account_id"],payee="Fixture supplier",
            obligation_type="bill",currency="USD",source_kind="fixture",source_ref="bill-one",
            amount_minor=1250,cadence="monthly",next_due_at="2027-01-03")
    def add(self,**changes):
        return self.store.add_obligation(**{**self.values,**changes})
    def test_exact_retry_and_concurrent_duplicate_keep_one_record(self):
        first=self.add()
        with ThreadPoolExecutor(max_workers=2) as ex:
            results=list(ex.map(lambda _:self.add(),range(2)))
        self.assertEqual([r["obligation_id"] for r in results],[first["obligation_id"]]*2)
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["active_obligations"],1)
    def test_changed_amount_or_due_date_held(self):
        self.add()
        for change in ({"amount_minor":500},{"next_due_at":"2027-01-04"}):
            with self.assertRaises(ValueError):
                self.add(**change)
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["active_obligations"],1)
    def test_unbound_obligation_does_not_duplicate_across_subjects(self):
        self.add(account_id=None)
        with self.assertRaises(ValueError):
            self.add(person_id="other-fixture",account_id=None)
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["active_obligations"],1)
    def test_historical_duplicate_preserved_for_review(self):
        r=self.add()
        with self.store.connect() as c:
            c.execute("INSERT INTO obligations SELECT 'historic-fixture-copy',person_id,account_id,payee,obligation_type,amount_minor,currency,cadence,next_due_at,status,source_kind,source_ref,metadata_json,created_at,updated_at FROM obligations WHERE obligation_id=?",(r["obligation_id"],))
        with self.assertRaises(ValueError):
            self.add()
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["active_obligations"],2)

if __name__=="__main__":
    unittest.main()
