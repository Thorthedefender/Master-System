"""Synthetic statement matching and exact accounting preview."""
import tempfile
import unittest
from pathlib import Path
from services.financial.msc_financial_store import FinancialStore
from services.financial.msc_financial_reconciliation import clean_statement, project_statement

class StatementTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=FinancialStore(Path(tmp.name)/"fixture.sqlite3")
        self.account=self.store.create_account(person_id="fixture",name="Training cash",account_type="cash",currency="USD")
        self.store.add_transaction(account_id=self.account["account_id"],amount_minor=-20,currency="USD",
            occurred_at="2027-01-01",description="Fixture",transaction_type="purchase",source_kind="statement_import",source_ref="a")
    def statement(self,rows=None,closing=80,currency="USD"):
        return {"source_kind":"statement_import","currency":currency,"opening_minor":100,"closing_minor":closing,
                "rows":rows if rows is not None else [{"source_ref":"a","amount_minor":-20}]}
    def preview(self,statement,person="fixture"):
        return self.store.preview_statement_reconciliation(person_id=person,account_id=self.account["account_id"],statement=statement)
    def test_exact_match_review_only_and_no_ledger_change(self):
        before=self.store.list_transactions(person_id="fixture")
        out=self.preview(self.statement())
        self.assertEqual(out["status"],"matched_review_only")
        self.assertEqual(out["difference_minor"],"0")
        self.assertEqual(out["matched"],1)
        self.assertFalse(out["ledger_changed"])
        self.assertEqual(self.store.list_transactions(person_id="fixture"),before)
    def test_unobserved_receipt_not_automatically_imported(self):
        out=self.preview(self.statement([{"source_ref":"b","amount_minor":-30}],closing=70))
        self.assertEqual(out["not_observed"],1)
        self.assertEqual(out["status"],"review_required")
        self.assertEqual(len(self.store.list_transactions(person_id="fixture")),1)
    def test_conflicting_amount_and_unbalanced_statement_are_separate(self):
        out=self.preview(self.statement([{"source_ref":"a","amount_minor":-21}],closing=79))
        self.assertEqual(out["held"],1)
        self.assertEqual(out["status"],"review_required")
        out=self.preview(self.statement(closing=90))
        self.assertEqual(out["difference_minor"],"10")
        self.assertEqual(out["status"],"held_unbalanced_statement")
    def test_invalid_and_duplicate_input_hold(self):
        with self.assertRaises(ValueError):
            self.preview(self.statement([{"source_ref":"a","amount_minor":-20}]*2,closing=60))
        with self.assertRaises(ValueError):
            self.preview(self.statement([{"source_ref":"a","amount_minor":1.25}]))
        with self.assertRaises(ValueError):
            self.preview(self.statement(currency="EUR"))
    def test_empty_statement_is_not_evidence_of_matching(self):
        out=self.preview(self.statement([],closing=100))
        self.assertEqual(out["status"],"empty_review_only")
        self.assertEqual(out["matched"],0)

    def test_selected_account_unavailable(self):
        with self.assertRaises(KeyError):
            self.preview(self.statement(),person="other-fixture")
    def test_exact_large_sum_not_float_coerced(self):
        clean=clean_statement({"source_kind":"statement_import","currency":"USD","opening_minor":0,
            "closing_minor":0,"rows":[{"source_ref":"a","amount_minor":2**63-1},{"source_ref":"b","amount_minor":2**63-1}]})
        self.assertEqual(project_statement(clean,[])["movement_minor"],str(2*(2**63-1)))

if __name__=="__main__":
    unittest.main()
