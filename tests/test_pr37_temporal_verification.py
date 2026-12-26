import unittest
from services.fabric.msc_temporal_verification import check,instant,FIELD

def local(value,fold=None):
    return {"local":value,"zone":"America/Chicago",**({"fold":fold} if fold is not None else {})}

def run(start,end,seconds):
    facts={"a":start,"b":end,"d":{"value":seconds,"unit":"s"}}
    return check({FIELD:[{"operation":"duration","start":"a","end":"b","target":"d"}]},facts)

class TemporalVerificationTests(unittest.TestCase):
    def test_spring_forward_elapsed_not_wall_clock(self):
        self.assertFalse(run(local("2026-03-08T01:30:00"),local("2026-03-08T03:30:00"),3600)["review_hold"])

    def test_nonexistent_local_time_held(self):
        self.assertTrue(run(local("2026-03-08T02:30:00"),"2026-03-08T09:00:00Z",1800)["review_hold"])

    def test_fall_fold_requires_explicit_choice(self):
        t="2026-11-01T01:30:00"
        self.assertTrue(run(local(t),local(t,1),3600)["review_hold"])
        self.assertFalse(run(local(t,0),local(t,1),3600)["review_hold"])

    def test_negative_elapsed_rejected(self):
        self.assertTrue(run("2026-01-01T02:00:00Z","2026-01-01T01:00:00Z",-3600)["review_hold"])

    def test_fractional_second_exact(self):
        self.assertFalse(run("2026-01-01T00:00:00.100000Z","2026-01-01T00:00:00.300000Z","0.2")["review_hold"])

    def test_naive_or_unknown_offset_held(self):
        for value in ("2026-01-01T00:00:00","2026-01-01T00:00:00-00:00"):
            self.assertTrue(run(value,"2026-01-01T01:00:00Z",3600)["review_hold"])

    def test_order_compares_instants_not_text(self):
        facts={"a":"2026-01-01T10:00:00+02:00","b":"2026-01-01T09:00:00Z"}
        self.assertFalse(check({FIELD:[{"operation":"before","start":"a","end":"b"}]},facts)["review_hold"])

    def test_no_check_not_certification(self):
        self.assertFalse(check({}, {})["all_temporal_claims_verified"])
