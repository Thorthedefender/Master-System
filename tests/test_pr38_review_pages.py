import tempfile
import unittest
from pathlib import Path
from services.financial.msc_financial_store import FinancialStore
from services.calendar.msc_calendar_store import CalendarStore
from services.storage.msc_review_page import project_page

class ReviewPageTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.fin=FinancialStore(Path(tmp.name)/"fin.db")
        self.cal=CalendarStore(Path(tmp.name)/"cal.db")
        self.ac=self.fin.create_account(person_id="fixture",name="Synthetic",account_type="cash",currency="USD")
        self.other=self.fin.create_account(person_id="other",name="Other",account_type="cash",currency="USD")
        self.calendar=self.cal.create_calendar(person_id="fixture",name="Synthetic",timezone="UTC")
        self.i=0
    def transaction(self,account,status="posted"):
        self.i+=1
        return self.fin.add_transaction(account_id=account["account_id"],amount_minor=2**53+1,
          currency="USD",occurred_at="2027-01-01",description="hidden-marker",transaction_type="purchase",
          status=status,source_kind="fixture",source_ref=f"source-{self.i}")
    def page(self,**kw):
        return self.fin.review_transaction_page(**dict({"person_id":"fixture","currency":"USD","limit":1},**kw))
    def test_exact_scoped_page_and_retry(self):
        self.transaction(self.ac);self.transaction(self.ac);self.transaction(self.other);self.transaction(self.ac,"pending")
        first=self.page()
        self.assertEqual(first["total"],2)
        self.assertEqual(first,self.page())
        self.assertEqual(first["items"][0]["amount_minor"],str(2**53+1))
        self.assertNotIn("hidden-marker",str(first))
        second=self.page(offset=1,snapshot=first["snapshot"])
        self.assertNotEqual(second["items"],first["items"])
        self.assertIsNone(second["next_offset"])
    def test_mutation_changes_selected_snapshot(self):
        self.transaction(self.ac);self.transaction(self.ac)
        first=self.page()
        self.transaction(self.other)
        self.assertEqual(self.page(snapshot=first["snapshot"]),first)
        self.transaction(self.ac)
        result=self.page(offset=1,snapshot=first["snapshot"])
        self.assertEqual(result["status"],"held")
        self.assertEqual(result["items"],[])
    def test_bounded_input_and_row_cap(self):
        with self.assertRaises(ValueError):self.page(offset=1)
        with self.assertRaises(ValueError):self.page(limit=True)
        result=project_page([{}]*501,scope=["fixture"],limit=1,offset=0,snapshot=None)
        self.assertEqual(result["reason"],"review_row_limit_exceeded")
        self.assertIsNone(result["total"])
    def test_calendar_empty_scope_and_scope_bound_snapshot(self):
        first=self.cal.review_timeline_page(person_id="fixture")
        self.assertEqual(first["total"],0)
        self.assertEqual(first["items"],[])
        other=self.cal.review_timeline_page(person_id="other",snapshot=first["snapshot"])
        self.assertEqual(other["status"],"held")
    def test_calendar_page_exact_counts_and_redaction(self):
        def add(ref,start):
            self.cal.add_event(calendar_id=self.calendar["calendar_id"],person_id="fixture",
                event_kind="meeting",title="hidden-marker",start_at=start,timezone="UTC",
                source_kind="manual",source_ref=ref)
        add("one","2027-01-01T12:00:00+00:00")
        add("two","2027-01-02T12:00:00+00:00")
        first=self.cal.review_timeline_page(person_id="fixture",limit=1)
        self.assertEqual(first["total"],2)
        self.assertNotIn("hidden-marker",str(first))
        second=self.cal.review_timeline_page(person_id="fixture",limit=1,offset=1,snapshot=first["snapshot"])
        self.assertNotEqual(first["items"],second["items"])
        add("three","2027-01-03T12:00:00+00:00")
        stale=self.cal.review_timeline_page(person_id="fixture",limit=1,offset=1,snapshot=first["snapshot"])
        self.assertEqual(stale["status"],"held")

    def test_malformed_historical_amount_and_type_are_held_without_echo(self):
        txn=self.transaction(self.ac)
        for column,value in (("amount_minor","private-amount-marker"),
                             ("transaction_type","private-type-marker"),
                             ("occurred_at","private-date-marker")):
            with self.fin.connect() as c:
                previous=c.execute("SELECT "+column+" FROM transactions WHERE transaction_id=?",
                                   (txn["transaction_id"],)).fetchone()[0]
                c.execute("UPDATE transactions SET "+column+"=? WHERE transaction_id=?",
                          (value,txn["transaction_id"]))
            result=self.page()
            self.assertEqual(result["status"],"held")
            self.assertEqual(result["items"],[])
            self.assertIsNone(result["total"])
            self.assertNotIn(value,str(result))
            with self.fin.connect() as c:
                c.execute("UPDATE transactions SET "+column+"=? WHERE transaction_id=?",
                          (previous,txn["transaction_id"]))
        self.assertEqual(self.page()["total"],1)

    def test_contradictory_account_currency_holds_only_selected_scope(self):
        txn=self.transaction(self.ac)
        self.transaction(self.other)
        with self.fin.connect() as c:
            c.execute("UPDATE accounts SET currency='EUR' WHERE account_id=?",(self.ac["account_id"],))
        self.assertEqual(self.page()["status"],"held")
        self.assertEqual(self.page(person_id="other")["total"],1)

    def test_missing_finance_file_held_not_created(self):
        self.fin.db_path.unlink()
        result=self.page()
        self.assertEqual(result["status"],"held")
        self.assertEqual(result["items"],[])
        self.assertFalse(self.fin.db_path.exists())
