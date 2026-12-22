import unittest
from datetime import datetime,timezone,timedelta
from services.fabric import msc_autonomy_maintenance_windows as w
from services.fabric import msc_autonomy_scheduler as s
from tests.test_pr37_autonomy_scheduler import SchedulerTests,definition,NOW

def policy(weekly,exceptions=None,zone="America/Chicago"):
    return {"timezone":zone,"weekly":weekly,"exceptions":exceptions or []}
def at(y,m,d,h,minute=0):
    return datetime(y,m,d,h,minute,tzinfo=timezone.utc)
def weekly(day,start,end):
    return {"weekday":day,"start":start,"end":end}

class MaintenanceWindowTests(unittest.TestCase):
    def test_overnight_and_week_rollover(self):
        d={"maintenance_windows":policy([weekly(6,"22:00","02:00")])}
        self.assertTrue(w.assess(d,at(2026,1,5,5))["allowed"])
        self.assertTrue(w.assess(d,at(2026,1,5,7,59))["allowed"])
        self.assertFalse(w.assess(d,at(2026,1,5,8))["allowed"])
    def test_fall_back_both_folds(self):
        d={"maintenance_windows":policy([weekly(6,"01:00","02:00")])}
        first=w.assess(d,at(2026,11,1,6,30));second=w.assess(d,at(2026,11,1,7,30))
        self.assertTrue(first["allowed"]);self.assertTrue(second["allowed"])
        self.assertEqual((first["fold"],second["fold"]),(0,1))
        self.assertFalse(w.assess(d,at(2026,11,1,8))["allowed"])
    def test_spring_gap_never_invents_local_time(self):
        d={"maintenance_windows":policy([weekly(6,"02:00","03:00")])}
        self.assertFalse(w.assess(d,at(2026,3,8,7,59))["allowed"])
        self.assertFalse(w.assess(d,at(2026,3,8,8))["allowed"])
    def test_explicit_exception_overrides_and_expires(self):
        row={"exception_id":"x","start_at":NOW.isoformat(),"end_at":(NOW+timedelta(hours=1)).isoformat(),"allow":True}
        d={"maintenance_windows":policy([], [row])}
        self.assertTrue(w.assess(d,NOW)["allowed"])
        self.assertFalse(w.assess(d,NOW+timedelta(hours=1))["allowed"])
        row["allow"]=False
        d={"maintenance_windows":policy([weekly(2,"17:00","19:00")],[row])}
        self.assertEqual(w.assess(d,NOW)["reason"],"explicit_deny")
    def test_malformed_or_overlapping_windows_fail(self):
        for p in (policy([weekly(0,"24:00","01:00")]),policy([weekly(0,"01:00","01:00")]),policy([weekly(0,"22:00","02:00"),weekly(1,"01:00","03:00")]),policy([],zone="Missing/Zone")):
            with self.assertRaises(ValueError):w.validate(p)
    def test_legacy_unrestricted_is_explicit(self):
        self.assertEqual(w.assess({},NOW)["reason"],"legacy_unrestricted")


    def test_lease_capped_at_subsecond_exception_boundary(self):
        start=NOW+timedelta(seconds=5,microseconds=123)
        row={"exception_id":"x","start_at":NOW.isoformat(),"end_at":start.isoformat(),"allow":True}
        d={"maintenance_windows":policy([], [row])}
        self.assertEqual(w.cap_lease(d,NOW,NOW+timedelta(seconds=30)),start)

class SchedulerWindowTests(unittest.TestCase):
    setUp=SchedulerTests.setUp
    policy=SchedulerTests.policy
    apply=SchedulerTests.apply
    nominate=SchedulerTests.nominate
    def test_closed_window_does_not_consume_slot(self):
        d=definition(maintenance_windows=policy([]))
        self.apply([d])
        before=s.schedule_row(self.con,"schedule-one")
        with self.assertRaises(PermissionError):self.nominate(environ=self.policy(d))
        self.assertEqual(s.schedule_row(self.con,"schedule-one"),before)
    def test_open_window_receipt_pinned(self):
        d=definition(maintenance_windows=policy([weekly(2,"17:00","19:00")]))
        self.apply([d]);r=self.nominate(environ=self.policy(d))
        self.assertTrue(r["maintenance_window"]["allowed"])
        self.assertEqual(r["maintenance_window"]["reason"],"weekly_window")

    def test_second_aligned_historical_offset_caps_lease(self):
        # Monrovia used UTC-00:44:30 in 1970, so a local minute
        # boundary occurs at UTC second 30, not UTC second 0.
        current=at(1970,1,5,0,45)+timedelta(seconds=20)
        d={"maintenance_windows":policy([weekly(0,"00:00","00:01")],zone="Africa/Monrovia")}
        self.assertTrue(w.assess(d,current)["allowed"])
        self.assertEqual(w.cap_lease(d,current,current+timedelta(seconds=30)),current+timedelta(seconds=10))

    def test_continuous_lease_cannot_cross_exception(self):
        from datetime import datetime,timezone,timedelta
        from services.fabric import msc_autonomy_maintenance_windows as w
        at=datetime(2026,1,1,tzinfo=timezone.utc)
        cutoff=at+timedelta(seconds=3)
        definition={"maintenance_windows":{"timezone":"UTC","weekly":[],"exceptions":[
            {"exception_id":"short","start_at":at.isoformat(),"end_at":cutoff.isoformat(),"allow":True}]}}
        self.assertEqual(w.require_continuous_lease(definition,at,cutoff),cutoff)
        with self.assertRaises(PermissionError):w.require_continuous_lease(definition,at,cutoff+timedelta(seconds=1))
