import unittest
from services.calendar.msc_calendar_recurrence import preview_recurrence
from services.calendar.msc_calendar_temporal import validate_interval
import test_pr38_calendar_temporal as base

class AdditionalCalendarTemporalStoreTests(base.TemporalInputTests):
    # Inherit baseline checks as actual store-level regressions.
    def test_noncanonical_offset_is_not_silently_normalized(self):
        for offset in ('+00:60','-05:99'):
            with self.subTest(offset=offset):
                self.assert_held('2027-02-03T12:00:00'+offset)
                self.assert_held('2027-02-03T12:00:00Z','2027-02-03T15:00:00'+offset)
    def test_invalid_boolean_marker_does_not_commit(self):
        for flag in ('false',2,{},None):
            with self.subTest(flag=flag):
                self.assert_held('2027-02-03',all_day=flag)
    def test_invalid_end_type_does_not_disappear(self):
        self.assert_held('2027-02-03T12:00Z',0)
    def test_candidate_bad_offset_no_write(self):
        with self.assertRaises(ValueError):
            self.store.register_candidate(person_id='fixture',event_kind='event',title='Fixture',
                start_at='2027-02-03T12:00:00+00:60',timezone='UTC',source_kind='fixture',source_ref='offset')
        self.assertEqual(self.store.state(person_id='fixture')['summary']['pending_candidates'],0)

class RecurrenceMetadataTests(unittest.TestCase):
    def test_bad_start_offset_denied(self):
        with self.assertRaises(ValueError):
            preview_recurrence(start='2027-02-03T12:00:00+00:60',zone_name='UTC',all_day=False,rule='FREQ=DAILY;COUNT=2')
    def test_invalid_metadata_held(self):
        for start,marker in ((None,False),('2027-02-03','false')):
            with self.subTest(start=start,marker=marker),self.assertRaises(ValueError):
                preview_recurrence(start=start,zone_name='UTC',all_day=marker,rule='FREQ=DAILY;COUNT=2')
    def test_noncanonical_offset_and_types_direct_validator(self):
        for start,end,marker in (('2027-02-03T12:00:00+00:60',None,False),('2027-02-03',None,'false'),(None,None,False)):
            with self.subTest(start=start,marker=marker),self.assertRaises(ValueError):
                validate_interval(start,end,'UTC',marker)
