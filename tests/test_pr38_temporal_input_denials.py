import unittest
from services.fabric.msc_temporal_verification import check,instant
from services.fabric.msc_numerical_verification import Unverified
from test_pr37_temporal_verification import run

class TemporalInputDenials(unittest.TestCase):
    def test_noncanonical_offset_minutes_are_held(self):
        for stamp in ("2026-01-01T10:00:00+00:60","2026-01-01T10:00:00-00:99"):
            self.assertTrue(run(stamp,"2026-01-01T10:00:00Z",3600)["review_hold"])
            with self.assertRaisesRegex(Unverified,"invalid_utc_offset"):
                instant(stamp)

    def test_invalid_projection_never_clear(self):
        for observations,facts in (({},[]),([],{}),(None,{})):
            with self.assertRaisesRegex(ValueError,"invalid_temporal_projection"):
                check(observations,facts)

    def test_canonical_offset_exact_elapsed(self):
        self.assertFalse(run("2026-01-01T10:00:00+01:00","2026-01-01T10:00:00Z",3600)["review_hold"])
