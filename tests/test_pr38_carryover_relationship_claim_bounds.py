import unittest
from services.fabric.msc_relationship_grounding import split_relationship_claims,relationship_key,hold_legacy_edges

class RelationshipClaimBoundsTests(unittest.TestCase):
    def test_malformed_or_deep_claim_input_held(self):
        with self.assertRaises(ValueError):split_relationship_claims({7:"fixture"})
        self.assertTrue(relationship_key(7))
        nested={}
        for i in range(12):nested={"nested":nested}
        with self.assertRaises(ValueError):split_relationship_claims(nested)
        with self.assertRaises(ValueError):split_relationship_claims({"values":[0]*4097})
    def test_paths_bounded_and_claim_count_exact(self):
        clean,receipt=split_relationship_claims({"records":[{"relationship":"synthetic"} for _ in range(250)]})
        self.assertEqual(receipt["held_claim_count"],250)
        self.assertEqual(len(receipt["held_claim_paths"]),200)
        self.assertEqual(receipt["accepted_scoped_edges"],[])
        self.assertTrue(all(not row for row in clean["records"]))
    def test_unreviewed_edges_are_held_with_no_authority(self):
        self.assertEqual(hold_legacy_edges([{"fixture":"edge"}])[0],[])
        self.assertEqual(hold_legacy_edges([{"fixture":"edge"}])[1]["accepted_edges"],0)
        with self.assertRaises(ValueError):hold_legacy_edges({"bad":"shape"})
