"""PR37-015 clock observation arithmetic only, no peer or cognitive operation."""
from datetime import datetime, timedelta, timezone
import unittest
from zoneinfo import ZoneInfo

from services.system.msc_clock_integrity import (
    clock_discontinuity, peer_clock_report, utc_timestamp,
)


class ClockIntegrityTests(unittest.TestCase):
    def test_utc_normalization_uses_actual_instant_across_fall_back(self):
        zone=ZoneInfo("America/Chicago")
        before=datetime(2026,11,1,1,59,59,tzinfo=zone,fold=0)
        after=datetime(2026,11,1,1,0,1,tzinfo=zone,fold=1)
        self.assertFalse(clock_discontinuity(before, after, 2))
        self.assertTrue(clock_discontinuity(after,before,2))
        report=peer_clock_report("Sun, 01 Nov 2026 07:00:00 GMT",before,after,2)
        self.assertEqual(report["status"],"within_observed_tolerance")
        self.assertEqual(report["offset_seconds"],0.0)
        self.assertFalse(report["causal_order_verified"])

    def test_invalid_types_overflow_and_naive_samples_held(self):
        stamp=datetime(2026,12,1,tzinfo=timezone.utc)
        samples=[(stamp,stamp,True),(stamp,stamp,float("nan")),(stamp,stamp,10**1000),
                 (stamp,stamp,-1),(stamp,stamp,"0"),(stamp.replace(tzinfo=None),stamp,0),
                 (None,stamp,0)]
        for a,b,elapsed in samples:
            with self.subTest(elapsed_type=type(elapsed)):
                self.assertTrue(clock_discontinuity(a,b,elapsed))
                report=peer_clock_report("Tue, 01 Dec 2026 00:00:00 GMT",a,b,elapsed)
                self.assertEqual(report["status"],"local_clock_discontinuity")
                self.assertIsNone(report["offset_seconds"])

    def test_malformed_or_oversized_date_headers_never_verify(self):
        wall=datetime(2026,12,1,tzinfo=timezone.utc)
        for value in (None, [], "x"*129, "nonascii-é", "invalid", "Tue, 01 Dec 2026 00:00:00"):
            with self.subTest(value=value):
                report=peer_clock_report(value,wall,wall,0)
                self.assertEqual(report["status"],"unknown")
                self.assertFalse(report["peer_identity_verified"])
        report=peer_clock_report("Tue, 01 Dec 2026 00:00:20 GMT",wall,wall,0)
        self.assertEqual(report["status"],"skew_suspected")
        self.assertFalse(report["causal_order_verified"])

    def test_timestamp_bounds_and_real_offset(self):
        self.assertEqual(utc_timestamp("2026-12-01T02:00:00+02:00"),
                         datetime(2026,12,1,tzinfo=timezone.utc))
        for invalid in (None, "x"*129, "2026-12-01T02:00:00",
                        "0001-01-01T00:00:00+23:59"):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                utc_timestamp(invalid)
