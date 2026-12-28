import tempfile
import unittest
from pathlib import Path
from services.financial.msc_financial_store import FinancialStore

class PlanningProposalTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=FinancialStore(Path(tmp.name)/"fixture.db")
    def budget(self,**kw):
        args=dict(person_id="fixture",proposal_id="proposal-1",currency="USD",
                  period="2027-01",amount_minor=200,source_ref="fixture-review")
        return self.store.record_budget_proposal(**dict(args,**kw))
    def goal(self,**kw):
        args=dict(person_id="fixture",proposal_id="proposal-2",currency="USD",
                  title="Synthetic goal",target_minor=300,source_ref="fixture-review",
                  target_at="2027-03-01")
        return self.store.record_goal_proposal(**dict(args,**kw))
    def test_budget_repeat_and_provenance(self):
        first=self.budget()
        self.assertEqual(first["status"],"draft")
        self.assertEqual(first["metadata"]["source_ref"],"fixture-review")
        self.assertEqual(first,self.budget())
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM budgets").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM financial_events").fetchone()[0],1)
    def test_scope_and_changed_facts_do_not_overwrite(self):
        first=self.budget()
        for kw in ({"person_id":"different-fixture"},{"amount_minor":201},{"source_ref":"other"}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.budget(**kw)
        self.assertEqual(first,self.budget())
    def test_goal_exact_record_and_no_ledger(self):
        first=self.goal()
        self.assertEqual(first,self.goal())
        self.assertEqual(first["target_minor"],300)
        self.assertEqual(first["status"],"draft")
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM balance_snapshots").fetchone()[0],0)
    def test_invalid_declarations(self):
        for kw in ({"amount_minor":True},{"amount_minor":-1},{"period":"2027-13"},{"category_id":"missing"},{"source_ref":""}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.budget(**kw)
        for kw in ({"target_minor":1.1},{"target_at":"unknown"},{"title":""},{"person_id":""}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.goal(**kw)
    def test_valid_category_audit_and_no_rewrite_on_interrupt(self):
        cat=self.store.create_category("Synthetic")
        self.budget(category_id=cat["category_id"])
        original=self.store._event
        def interrupted(*a,**k):raise RuntimeError("fixture interruption")
        self.store._event=interrupted
        try:
            with self.assertRaises(RuntimeError):self.goal()
        finally:self.store._event=original
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM goals").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM budgets").fetchone()[0],1)
        self.assertEqual(self.goal()["status"],"draft")
