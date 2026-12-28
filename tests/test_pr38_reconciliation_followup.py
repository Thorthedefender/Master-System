import unittest
from services.financial.msc_financial_reconciliation import clean_statement,project_statement,project_transfer_pair
import test_pr38_financial_transfer_preview as base

class StatementReceiptTypeTests(unittest.TestCase):
    def test_corrupt_numeric_receipts_are_not_matches(self):
        clean=clean_statement({'source_kind':'fixture','currency':'USD','opening_minor':0,'closing_minor':1,'rows':[{'source_ref':'a','amount_minor':1}]})
        for malformed in (True,1.0,'1'):
            with self.subTest(kind=type(malformed)):
                out=project_statement(clean,[{'source_ref':'a','amount_minor':malformed,'currency':'USD','status':'posted'}])
                self.assertEqual(out['matched'],0)
                self.assertEqual(out['held'],1)
                self.assertFalse(out['ledger_changed'])
    def test_transfer_noninteger_receipt_held(self):
        a={'transaction_id':'a','account_id':'a','amount_minor':'-12','currency':'USD','status':'posted','transaction_type':'transfer','occurred_at':'2027-01-01'}
        b={**a,'transaction_id':'b','account_id':'b','amount_minor':12}
        out=project_transfer_pair(a,b)
        self.assertEqual(out['status'],'held')
        self.assertFalse(out['payment_performed'])

class TransferDateTests(base.TransferPreviewTests):
    def test_invalid_offset_and_week_date_held(self):
        a=self.record(self.a,-12)
        for stamp in ('2027-01-01T12:00:00+00:60','2027-W01-1T12:00'):
            b=self.record(self.b,12,stamp)
            with self.subTest(stamp=stamp):
                before=self.store.list_transactions(person_id='fixture')
                out=self.preview(a,b)
                self.assertEqual(out['reason'],'transaction_date_unavailable')
                self.assertEqual(self.store.list_transactions(person_id='fixture'),before)
    def test_valid_explicit_offset_retains_recorded_day(self):
        a=self.record(self.a,-12,'2027-01-01T23:59:00-06:00')
        b=self.record(self.b,12,'2027-01-04T00:00:00+01:00')
        self.assertEqual(self.preview(a,b)['status'],'ready_for_review')
