import unittest
from services.fabric.msc_source_authority import source_descriptor,review_order,authority_report

class SourceAuthorityReviewTests(unittest.TestCase):
    def test_review_order_does_not_carry_unverified_authority_flags(self):
        first={"source":"fixture-a","value":2,"authority":source_descriptor("world_receipt","fixture-a"),"confidence":.1}
        later={"source":"fixture-b","value":9,"authority":{"lane":"reported_observation","identity":"fixture-b",
            "rank":999,"source_authenticated":True,"authority_granted":True},"confidence":1}
        ordered=review_order([later,first])
        self.assertEqual([x["value"] for x in ordered],[2,9])
        self.assertEqual(ordered[1]["authority"]["rank"],20)
        self.assertFalse(ordered[1]["authority"]["source_authenticated"])
        self.assertFalse(ordered[1]["authority"]["authority_granted"])
        self.assertTrue(later["authority"]["authority_granted"]) # caller not mutated
        report=authority_report(ordered)
        self.assertIsNone(report["automatic_winner"])
        self.assertFalse(report["confidence_combined"])
    def test_same_unknown_lane_claim_does_not_inflate_identity_counts(self):
        a={"source":"fixture","value":3,"authority":{"lane":"unknown-one","identity":"same"}}
        b={"source":"fixture","value":3,"authority":{"lane":"unknown-two","identity":"same"}}
        self.assertEqual(authority_report([a,b])["distinct_claims"],1)
        self.assertEqual(review_order([a,b])[0]["authority"]["lane"],"legacy_unknown")
    def test_nonfinite_or_invalid_candidate_metadata_holds(self):
        for row in ({"value":float("nan")},{"value":object()},
                    {"value":2,"authority":{"lane":"reported_observation","identity":[]}},{"value":2,"authority":{"identity":"x"*301}}):
            with self.subTest(value=type(row["value"])),self.assertRaises(ValueError):
                review_order([row])
    def test_repeated_distinct_values_remain_contested_without_auto_winner(self):
        a={"source":"fixture","value":2,"authority":source_descriptor("legacy_unknown","fixture")}
        b={"source":"fixture","value":3,"authority":source_descriptor("legacy_unknown","fixture")}
        report=authority_report([a,a,b])
        self.assertEqual(report["distinct_claims"],2)
        self.assertEqual(report["distinct_source_identities"],1)
        self.assertIsNone(report["automatic_winner"])
