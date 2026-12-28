import unittest
from datetime import datetime
from services.fabric.msc_conflict_review import authorize
import test_pr37_conflict_review

class ReviewInputDenials(unittest.TestCase):
    def test_invalid_header_container_holds(self):
        for headers in (None,[],42):
            with self.assertRaisesRegex(PermissionError,"conflict_review_grant_required"):
                authorize(headers,environ={})

    def test_unusable_review_time_holds(self):
        for now in (datetime(2026,1,1),"invalid",False):
            with self.assertRaisesRegex(PermissionError,"conflict_review_time_invalid"):
                authorize({"Authorization":"Bearer "+"x"*40},environ={},now=now)

class ReviewStoreDenials(unittest.TestCase):
    def test_invalid_header_does_not_modify_snapshot(self):
        fixture=test_pr37_conflict_review.ScopedReviewTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        before=fixture.store.get(fixture.row["conflict_id"])
        with self.assertRaises(PermissionError):
            fixture.resolve(headers=[1])
        after=fixture.store.get(fixture.row["conflict_id"])
        self.assertEqual(after,before)
