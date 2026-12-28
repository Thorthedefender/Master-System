"""Actual SQL fixture-trigger failures at the plain event transaction boundary."""
from contextlib import closing
import unittest
import test_pr51_calendar_bounded_batch as fixture

class CalendarAtomicProjectionTests(unittest.TestCase):
    setUp=fixture.CalendarBatchTests.setUp
    batch=fixture.CalendarBatchTests.batch
    counts=fixture.CalendarBatchTests.counts

    def trigger(self, action, *, index=0):
        # Fixed SQL statements from disposable test fixture only.
        with closing(self.store.connect()) as c,c:
            c.execute(f"""CREATE TRIGGER fixture_projection AFTER INSERT ON events
                         WHEN NEW.source_ref='fixture-{index}'
                         BEGIN {action}; END""")

    def drop_trigger(self):
        with closing(self.store.connect()) as c,c:
            c.execute("DROP TRIGGER fixture_projection")

    def assert_no_new_effect(self, result, expected=0):
        self.assertEqual(result["status"],"held")
        self.assertEqual(result["next_index"],expected)
        self.assertEqual(len(result["receipts"]),expected)
        self.assertEqual(self.counts(),(expected,expected))
        self.assertEqual(self.store.audit_integrity()["status"],"consistent_receipts")
        self.assertEqual(self.store.connection_diagnostics()["active"],0)

    def test_first_event_transform_rolls_back_receipt(self):
        self.trigger("UPDATE events SET title='changed' WHERE event_id=NEW.event_id")
        before=self.store.db_path.read_bytes()
        result=self.batch()
        self.assert_no_new_effect(result)
        self.assertEqual(result["reason"],"receipt_projection_conflict")
        self.assertEqual(self.store.db_path.read_bytes(),before)

    def test_committed_prefix_retained_and_exact_resume(self):
        self.trigger("UPDATE events SET description='unexpected' WHERE event_id=NEW.event_id",index=1)
        result=self.batch()
        self.assert_no_new_effect(result,1)
        self.drop_trigger()
        again=self.batch(expected_batch_sha256=result["batch_sha256"])
        self.assertEqual(again["status"],"complete")
        self.assertEqual(again["receipts"][0]["audit_receipt_sha256"],result["receipts"][0]["audit_receipt_sha256"])
        self.assertTrue(again["receipts"][0]["replayed"])
        self.assertEqual(self.counts(),(3,3))

    def test_missing_event_postcondition_typed_hold(self):
        self.trigger("DELETE FROM events WHERE event_id=NEW.event_id")
        result=self.batch()
        self.assert_no_new_effect(result)
        self.assertEqual(result["reason"],"receipt_projection_conflict")

    def test_metadata_transform_rolls_back(self):
        self.trigger("UPDATE events SET metadata_json='{\"fixture\":true}' WHERE event_id=NEW.event_id")
        result=self.batch()
        self.assert_no_new_effect(result)
        self.assertEqual(result["reason"],"receipt_projection_conflict")

    def test_existing_mismatched_projection_is_not_changed(self):
        self.batch(self.rows[:1])
        with closing(self.store.connect()) as c,c:
            c.execute("UPDATE events SET title='changed' WHERE source_ref='fixture-0'")
        before=self.store.db_path.read_bytes()
        result=self.batch(self.rows[:1])
        self.assertEqual(result["reason"],"receipt_projection_conflict")
        self.assertEqual(result["receipts"],[])
        self.assertEqual(self.counts(),(1,1))
        self.assertEqual(self.store.db_path.read_bytes(),before)

    def test_fault_after_audit_insertion_rolls_back_effect_and_audit(self):
        # A trigger on the audit append itself modifies the event in the
        # same transaction, i.e. after the initial event insert.
        with closing(self.store.connect()) as c,c:
            c.execute("""CREATE TRIGGER fixture_late_transform AFTER INSERT ON calendar_events_audit
                      WHEN NEW.event_type='EVENT_RECORDED'
                      BEGIN UPDATE events SET title='changed' WHERE event_id=NEW.entity_id; END""")
        result=self.batch()
        self.assert_no_new_effect(result)
        self.assertEqual(result["reason"],"receipt_projection_conflict")
