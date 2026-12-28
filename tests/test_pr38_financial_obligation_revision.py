import unittest
import test_pr38_financial_obligation_retirement as base
from unittest.mock import patch

class ObligationRevisionTests(base.ObligationRetirementTests):
    def revise(self,**kw):
        args=dict(person_id="fixture",obligation_id=self.original["obligation_id"],
             expected_updated_at=self.original["updated_at"],review_ref="edit-1",
             amount_minor=200,next_due_at="2027-01-15",confirm=True,actor="fixture-owner")
        return self.store.revise_reviewed_obligation(**dict(args,**kw))

    def test_revised_obligation_preserves_history_and_forecast_uses_successor(self):
        result=self.revise()
        self.assertNotEqual(result["obligation_id"],self.original["obligation_id"])
        self.assertEqual(result["amount_minor"],200)
        self.assertEqual(result["next_due_at"],"2027-01-15")
        self.assertEqual(result,self.revise())
        with self.store.connect() as c:
            old=c.execute("SELECT status,amount_minor,next_due_at FROM obligations WHERE obligation_id=?",(self.original["obligation_id"],)).fetchone()
            self.assertEqual(tuple(old),("ended",100,"2027-01-01"))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM obligations").fetchone()[0],2)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],0)
        forecast=self.store.preview_recorded_due_dates(person_id="fixture",currency="USD",start="2027-01-01",end="2027-01-31")
        self.assertEqual(forecast["known_expense_minor"],"200")
        self.assertEqual(len(forecast["recorded_due_dates"]),1)
    def test_stale_wrong_scope_or_missing_confirmation_held(self):
        with self.assertRaises(KeyError):self.revise(person_id="other-fixture")
        for changes in ({"expected_updated_at":"stale"},{"confirm":False},{"amount_minor":1.5},{"next_due_at":"2027-13-01"}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.revise(**changes)
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM obligations").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT status FROM obligations").fetchone()[0],"active")
    def test_conflicting_retry_does_not_create_another_obligation(self):
        self.revise()
        for changes in ({"review_ref":"different"},{"amount_minor":300},{"actor":"other-fixture"}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.revise(**changes)
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM obligations").fetchone()[0],2)
    def test_audit_interruption_preserves_original_and_no_successor(self):
        with patch.object(self.store,"_event",side_effect=RuntimeError("fixture interruption")):
            with self.assertRaises(RuntimeError):self.revise()
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM obligations").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT status FROM obligations").fetchone()[0],"active")
        self.assertEqual(self.revise()["amount_minor"],200)
    def test_retired_record_cannot_be_revised_using_old_review(self):
        self.retire()
        with self.assertRaises(ValueError):self.revise()

    def test_concurrent_exact_revision_returns_one_successor(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:self.revise(),range(2)))
        self.assertEqual(results[0],results[1])
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM obligations").fetchone()[0],2)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM financial_events WHERE event_type='OBLIGATION_REVISED'").fetchone()[0],1)
    def test_historical_duplicate_source_is_not_silently_corrected(self):
        with self.store.connect() as c:
            c.execute("""INSERT INTO obligations SELECT 'duplicate',person_id,account_id,payee,
                       obligation_type,amount_minor,currency,cadence,next_due_at,status,source_kind,
                       source_ref,metadata_json,created_at,updated_at FROM obligations WHERE obligation_id=?""",
                       (self.original["obligation_id"],))
        with self.assertRaises(ValueError):self.revise()
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM obligations WHERE status='active'").fetchone()[0],2)
