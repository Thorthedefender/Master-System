import tempfile
import unittest
from pathlib import Path

from services.financial.msc_financial_store import FinancialStore
from services.financial.msc_financial_forecast import project_due_dates

class ForecastTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=FinancialStore(Path(tmp.name)/"fixture.sqlite3")
        self.i=0
    def record(self,amount=100,kind="bill",date="2027-01-15",person="fixture",currency="USD"):
        self.i+=1
        return self.store.add_obligation(person_id=person,payee="Synthetic",obligation_type=kind,
            currency=currency,source_kind="fixture",source_ref=f"event:{self.i}",amount_minor=amount,
            cadence="monthly",next_due_at=date)
    def preview(self,**kwargs):
        return self.store.preview_recorded_due_dates(**dict({"person_id":"fixture","currency":"USD",
                     "start":"2027-01-01","end":"2027-01-31"},**kwargs))
    def test_exact_facts_not_recurring_inference(self):
        self.record(2**63-1,"income");self.record(2**63-1,"income");self.record(10)
        self.record(999,date="2027-02-01")
        result=self.preview()
        self.assertEqual(result["known_income_minor"],str(2*(2**63-1)))
        self.assertEqual(result["known_expense_minor"],"10")
        self.assertEqual(len(result["recorded_due_dates"]),3)
        self.assertFalse(result["complete_forecast"])
        self.assertFalse(result["payment_performed"])
    def test_scope_and_currency(self):
        self.record(20);self.record(99,person="different");self.record(102,currency="EUR")
        result=self.preview()
        self.assertEqual(result["known_expense_minor"],"20")
        self.assertEqual(len(result["recorded_due_dates"]),1)
    def test_explicit_uncertainty(self):
        self.record(None);self.record(-1);self.record(20,date=None);self.record(30,"other")
        result=self.preview()
        self.assertEqual(result["status"],"review_required")
        self.assertEqual(len(result["unknowns"]),4)
        self.assertEqual(result["known_expense_minor"],"0")
    def test_no_writes_or_mutable_time_dependence(self):
        self.record()
        before=self.store.db_path.read_bytes()
        self.assertEqual(self.preview(),self.preview())
        self.assertEqual(self.store.db_path.read_bytes(),before)
    def test_bounded_inputs(self):
        for options in ({"person_id":""},{"start":"2027-01-01T00:00:00Z"},
                        {"end":"2026-12-31"},{"end":"2029-01-01"}):
            with self.subTest(options=options),self.assertRaises(ValueError):self.preview(**options)
        result=project_due_dates([{}]*501,start="2027-01-01",end="2027-01-31",currency="USD")
        self.assertEqual(result["status"],"held")
    def test_paused_and_ended_excluded(self):
        first=self.record(100);second=self.record(200);self.record(300)
        with self.store.connect() as c:
            c.execute("UPDATE obligations SET status='paused' WHERE obligation_id=?",(first["obligation_id"],))
            c.execute("UPDATE obligations SET status='ended' WHERE obligation_id=?",(second["obligation_id"],))
        self.assertEqual(self.preview()["known_expense_minor"],"300")
