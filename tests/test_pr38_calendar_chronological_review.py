import tempfile
import unittest
from pathlib import Path
from services.calendar.msc_calendar_store import CalendarStore

class ChronologicalReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=CalendarStore(Path(tmp.name)/"fixture.db")
        self.cal=self.store.create_calendar(person_id="fixture",name="Fixture",timezone="UTC")
        self.i=0
    def event(self,start,zone="UTC",all_day=False):
        self.i+=1
        return self.store.add_event(calendar_id=self.cal["calendar_id"],person_id="fixture",event_kind="event",
            title="private-fixture-marker",start_at=start,timezone=zone,all_day=all_day,
            source_kind="fixture",source_ref=f"fixture-{self.i}")
    def page(self,**kw):
        return self.store.review_timeline_page(**dict({"person_id":"fixture","limit":10},**kw))
    def test_timed_order_is_absolute_instant_not_local_text(self):
        later=self.event("2027-01-01T09:00-06:00")
        earlier=self.event("2027-01-01T14:00Z")
        rows=self.page()
        self.assertEqual([r["event_id"] for r in rows["items"]],[earlier["event_id"],later["event_id"]])
        self.assertEqual(rows["items"][1]["time_precision"],"instant")
        self.assertEqual(rows["items"][1]["start_utc"],"2027-01-01T15:00:00+00:00")
    def test_date_precision_is_kept_separate_without_guessed_midnight(self):
        date=self.event("2027-01-01",all_day=True)
        timed=self.event("2027-01-01T12:00Z")
        rows=self.page()
        self.assertEqual(rows["ordering"],"timed_instants_then_date_precision_then_held")
        self.assertEqual([r["event_id"] for r in rows["items"]],[timed["event_id"],date["event_id"]])
        self.assertEqual(rows["items"][1]["time_precision"],"date")
        self.assertIsNone(rows["items"][1]["start_utc"])
    def test_ambiguous_legacy_wall_time_held_without_echo(self):
        event=self.event("2027-01-01T09:00Z")
        with self.store.connect() as c:c.execute("UPDATE events SET start_at='2027-11-07T01:30',timezone='America/Chicago' WHERE event_id=?",(event["event_id"],))
        first=self.page()
        self.assertEqual(first["items"][0]["time_precision"],"held")
        self.assertIsNone(first["items"][0]["start_at"])
        self.assertIsNone(first["items"][0]["start_utc"])
        with self.store.connect() as c:c.execute("UPDATE events SET start_at='private-marker' WHERE event_id=?",(event["event_id"],))
        stale=self.page(snapshot=first["snapshot"])
        self.assertEqual(stale["status"],"held")
        self.assertNotIn("private-marker",str(self.page()))
    def test_equal_instants_stable_scoped_page_and_original_rows_untouched(self):
        a=self.event("2027-01-01T09:00-06:00")
        b=self.event("2027-01-01T15:00Z")
        before=self.store.db_path.read_bytes()
        first=self.page(limit=1)
        self.assertEqual(first["items"][0]["event_id"],min(a["event_id"],b["event_id"]))
        second=self.page(limit=1,offset=1,snapshot=first["snapshot"])
        self.assertEqual(second["items"][0]["event_id"],max(a["event_id"],b["event_id"]))
        self.assertEqual(self.store.db_path.read_bytes(),before)
    def test_legacy_date_only_without_all_day_remains_date_precision(self):
        e=self.event("2027-01-01",all_day=False)
        result=self.page()["items"][0]
        self.assertEqual(result["event_id"],e["event_id"])
        self.assertEqual(result["time_precision"],"date")
        self.assertIsNone(result["start_utc"])
    def test_invalid_stored_all_day_marker_is_held(self):
        e=self.event("2027-01-01T09:00Z")
        with self.store.connect() as c:c.execute("UPDATE events SET all_day=2 WHERE event_id=?",(e["event_id"],))
        self.assertEqual(self.page()["items"][0]["time_precision"],"held")
    def test_history_over_review_limit_does_not_produce_truncated_chronology(self):
        first=self.event("2027-01-01T09:00Z")
        from services.storage.msc_review_page import MAX_REVIEW_ROWS
        with self.store.connect() as c:
            c.executemany("""INSERT INTO events SELECT ?,calendar_id,person_id,event_kind,title,description,
                start_at,end_at,all_day,timezone,location,recurrence_rule,status,source_kind,?,source_sha256,
                confidence,metadata_json,supersedes_id,created_at,updated_at FROM events WHERE event_id=?""",
                [(f'synthetic-{i}',f'synthetic-{i}',first["event_id"]) for i in range(MAX_REVIEW_ROWS)])
        result=self.page()
        self.assertEqual(result["status"],"held")
        self.assertEqual(result["reason"],"review_row_limit_exceeded")
        self.assertEqual(result["items"],[])
