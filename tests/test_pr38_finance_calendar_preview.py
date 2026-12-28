import tempfile
import unittest
from pathlib import Path
from services.financial.msc_financial_store import FinancialStore
from services.calendar.msc_calendar_store import CalendarStore
from services.financial.msc_finance_calendar_preview import preview_obligation_link

class FinanceCalendarPreviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.fin=FinancialStore(Path(tmp.name)/"finance.db")
        self.cal=CalendarStore(Path(tmp.name)/"calendar.db")
        self.ob=self.fin.add_obligation(person_id="fixture",payee="private-marker",obligation_type="bill",
            currency="USD",amount_minor=987654321,next_due_at="2027-01-15",source_kind="fixture",source_ref="secret-marker")
        self.calendar=self.cal.create_calendar(person_id="fixture",name="Synthetic",timezone="UTC")
    def preview(self,**kw):
        args=dict(person_id="fixture",obligation_id=self.ob["obligation_id"],
                  calendar_id=self.calendar["calendar_id"],expected_obligation_revision=self.ob["updated_at"])
        return preview_obligation_link(self.fin,self.cal,**dict(args,**kw))
    def test_minimal_review_projection_no_writes(self):
        result=self.preview()
        self.assertEqual(result["status"],"review_required")
        self.assertEqual(result["preview"]["start_at"],"2027-01-15")
        self.assertEqual(result,self.preview())
        self.assertFalse(result["authority_verified"])
        self.assertFalse(result["candidate_created"])
        self.assertFalse(result["event_created"])
        for marker in ("private-marker","987654321","secret-marker"):
            self.assertNotIn(marker,str(result))
        with self.cal.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM calendar_candidates").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM events").fetchone()[0],0)
    def test_missing_and_foreign_are_same(self):
        missing=self.preview(obligation_id="missing")
        self.assertEqual(missing,self.preview(person_id="other-fixture"))
        other=self.cal.create_calendar(person_id="other-fixture",name="Other",timezone="UTC")
        self.assertEqual(missing,self.preview(calendar_id=other["calendar_id"]))
    def test_stale_or_retired_obligation(self):
        self.assertEqual(self.preview(expected_obligation_revision="wrong")["reason"],"obligation_revision_changed")
        self.fin.retire_reviewed_obligation(person_id="fixture",obligation_id=self.ob["obligation_id"],
          expected_updated_at=self.ob["updated_at"],review_ref="review")
        self.assertEqual(self.preview()["reason"],"selected_records_inactive")
    def test_date_unknown_held(self):
        ob=self.fin.add_obligation(person_id="fixture",payee="Synthetic",obligation_type="bill",
             currency="USD",source_kind="fixture",source_ref="unknown",next_due_at=None)
        self.assertEqual(self.preview(obligation_id=ob["obligation_id"],
            expected_obligation_revision=ob["updated_at"])["reason"],"date_or_calendar_zone_unavailable")

    def test_ambiguous_historical_source_is_held(self):
        # Simulate a pre-integrity-rule historical duplicate in a disposable DB.
        with self.fin.connect() as c:
            c.execute("""INSERT INTO obligations SELECT 'duplicate', person_id,
                       account_id, payee, obligation_type, amount_minor, currency,
                       cadence, '2027-12-15', status, source_kind, source_ref,
                       metadata_json, created_at, updated_at FROM obligations
                       WHERE obligation_id=?""",(self.ob["obligation_id"],))
        before=self.fin.db_path.read_bytes()
        result=self.preview()
        self.assertEqual(result["status"],"held")
        self.assertNotIn("secret-marker",str(result))
        self.assertEqual(self.fin.db_path.read_bytes(),before)

    def test_unusable_source_is_held(self):
        with self.fin.connect() as c:
            c.execute("UPDATE obligations SET source_ref='' WHERE obligation_id=?",
                      (self.ob["obligation_id"],))
        self.assertEqual(self.preview()["status"],"held")

    def test_missing_database_is_unavailable_not_created(self):
        self.cal.db_path.unlink()
        result=self.preview()
        self.assertEqual(result["status"],"held")
        self.assertFalse(self.cal.db_path.exists())

    def test_missing_calendar_revision_is_held(self):
        with self.cal.connect() as c:
            c.execute("UPDATE calendars SET updated_at='' WHERE calendar_id=?",
                      (self.calendar["calendar_id"],))
        self.assertEqual(self.preview()["status"],"held")

    def test_review_recheck_exact_and_read_only(self):
        initial=self.preview()
        before=(self.fin.db_path.read_bytes(),self.cal.db_path.read_bytes())
        verified=self.preview(expected_review_sha256=initial["review_sha256"])
        self.assertEqual(verified["status"],"review_required")
        self.assertEqual(verified["review_sha256"],initial["review_sha256"])
        self.assertTrue(verified["prior_review_matches"])
        self.assertFalse(verified["authority_verified"])
        self.assertFalse(verified["candidate_created"])
        self.assertEqual(before,(self.fin.db_path.read_bytes(),self.cal.db_path.read_bytes()))

    def test_recheck_changed_source_with_same_revision_held(self):
        initial=self.preview()
        with self.fin.connect() as c:
            c.execute("UPDATE obligations SET source_ref='replacement-marker' WHERE obligation_id=?",
                      (self.ob["obligation_id"],))
        result=self.preview(expected_review_sha256=initial["review_sha256"])
        self.assertEqual(result["status"],"held")
        self.assertEqual(result["reason"],"link_review_changed")
        self.assertNotIn("replacement-marker",str(result))
        self.assertNotIn("preview",result)

    def test_recheck_calendar_revision_and_due_changes_held(self):
        initial=self.preview()
        with self.cal.connect() as c:
            c.execute("UPDATE calendars SET updated_at='changed' WHERE calendar_id=?",
                      (self.calendar["calendar_id"],))
        self.assertEqual(self.preview(expected_review_sha256=initial["review_sha256"])["reason"],
                         "link_review_changed")
        fresh=self.preview()
        with self.fin.connect() as c:
            c.execute("UPDATE obligations SET next_due_at='2027-02-02' WHERE obligation_id=?",
                      (self.ob["obligation_id"],))
        self.assertEqual(self.preview(expected_review_sha256=fresh["review_sha256"])["reason"],
                         "link_review_changed")

    def test_review_pin_validation_and_cross_scope(self):
        initial=self.preview()
        for bad in ("",True,"f"*63,"G"*64):
            with self.assertRaises(ValueError):
                self.preview(expected_review_sha256=bad)
        foreign=self.preview(person_id="other",expected_review_sha256=initial["review_sha256"])
        absent=self.preview(obligation_id="missing",expected_review_sha256=initial["review_sha256"])
        self.assertEqual(foreign,absent)
        self.assertNotIn("preview",foreign)
