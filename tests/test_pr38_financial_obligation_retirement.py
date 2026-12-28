import tempfile
import unittest
from pathlib import Path
from services.financial.msc_financial_store import FinancialStore

class ObligationRetirementTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=FinancialStore(Path(tmp.name)/"fixture.db")
        self.original=self.store.add_obligation(person_id="fixture",payee="Synthetic",
                    obligation_type="subscription",currency="USD",source_kind="fixture",
                    source_ref="record-1",amount_minor=100,next_due_at="2027-01-01")
    def retire(self,**kw):
        args=dict(person_id="fixture",obligation_id=self.original["obligation_id"],
                expected_updated_at=self.original["updated_at"],review_ref="review-1")
        return self.store.retire_reviewed_obligation(**dict(args,**kw))
    def test_retire_preserves_facts_and_retry(self):
        result=self.retire()
        self.assertEqual(result["status"],"ended")
        self.assertEqual(result["amount_minor"],self.original["amount_minor"])
        self.assertEqual(result["source_ref"],self.original["source_ref"])
        self.assertEqual(result,self.retire())
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM obligations").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM financial_events WHERE event_type='OBLIGATION_RETIRED'").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],0)
    def test_conflicting_scope_revision_and_review(self):
        with self.assertRaises(KeyError):self.retire(person_id="other-fixture")
        with self.assertRaises(ValueError):self.retire(expected_updated_at="stale")
        result=self.retire()
        with self.assertRaises(ValueError):self.retire(review_ref="different-review")
        self.assertEqual(result,self.retire())
    def test_audit_interruption_rolls_back(self):
        original=self.store._event
        def interrupted(*args,**kwargs):raise RuntimeError("fixture interruption")
        self.store._event=interrupted
        try:
            with self.assertRaises(RuntimeError):self.retire()
        finally:self.store._event=original
        with self.store.connect() as c:
            row=c.execute("SELECT status,updated_at FROM obligations").fetchone()
            self.assertEqual(row["status"],"active")
            self.assertEqual(row["updated_at"],self.original["updated_at"])
        self.assertEqual(self.retire()["status"],"ended")
    def test_forecast_excludes_ended_record(self):
        self.retire()
        result=self.store.preview_recorded_due_dates(person_id="fixture",currency="USD",
                                                      start="2027-01-01",end="2027-01-31")
        self.assertEqual(result["known_expense_minor"],"0")
        self.assertEqual(result["recorded_due_dates"],[])
