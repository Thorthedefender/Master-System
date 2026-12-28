import test_pr38_financial_forecast as base

class ForecastSourceIntegrityTests(base.ForecastTests):
    def test_historical_duplicate_not_double_counted(self):
        first=self.record(100)
        self.record(50)
        with self.store.connect() as c:
            c.execute("INSERT INTO obligations SELECT 'fixture-copy',person_id,account_id,payee,obligation_type,amount_minor,currency,cadence,next_due_at,status,source_kind,source_ref,metadata_json,created_at,updated_at FROM obligations WHERE obligation_id=?",(first['obligation_id'],))
        before=self.store.db_path.read_bytes()
        result=self.preview()
        self.assertEqual(result['status'],'review_required')
        self.assertEqual(result['known_expense_minor'],'50')
        self.assertEqual({r['obligation_id'] for r in result['unknowns']},{first['obligation_id'],'fixture-copy'})
        self.assertEqual(self.store.db_path.read_bytes(),before)
    def test_conflicting_duplicate_outside_window_still_held(self):
        first=self.record(100)
        with self.store.connect() as c:
            c.execute("INSERT INTO obligations SELECT 'fixture-copy',person_id,account_id,payee,obligation_type,amount_minor,currency,cadence,'2027-02-15',status,source_kind,source_ref,metadata_json,created_at,updated_at FROM obligations WHERE obligation_id=?",(first['obligation_id'],))
        result=self.preview()
        self.assertEqual(result['known_expense_minor'],'0')
        self.assertEqual(len(result['unknowns']),2)
    def test_missing_source_is_unknown_not_known_amount(self):
        first=self.record(100)
        with self.store.connect() as c:
            c.execute("UPDATE obligations SET source_ref='' WHERE obligation_id=?",(first['obligation_id'],))
        result=self.preview()
        self.assertEqual(result['known_expense_minor'],'0')
        self.assertEqual(result['status'],'review_required')
        self.assertEqual(result['unknowns'][0]['reason'],'source_reference_unavailable')
