import unittest
from services.fabric.msc_identity_grounding import split_identity_claims,identity_key

class IdentityClaimBoundsTests(unittest.TestCase):
    def test_structural_invalidity_holds_before_any_binding(self):
        with self.assertRaises(ValueError):split_identity_claims({12:"fixture"})
        self.assertTrue(identity_key(12))
        nested={}
        for i in range(12):nested={"nested":nested}
        with self.assertRaises(ValueError):split_identity_claims(nested)
        with self.assertRaises(ValueError):split_identity_claims({"values":[0]*4097})
    def test_held_count_is_exact_but_paths_bounded(self):
        data=[{"identity_id":"synthetic"} for _ in range(250)]
        cleaned,report=split_identity_claims({"records":data})
        self.assertEqual(report["held_claim_count"],250)
        self.assertEqual(len(report["held_claim_paths"]),200)
        self.assertTrue(all(not row for row in cleaned["records"]))
        self.assertEqual(report["confirmed_bindings"],[])
        self.assertFalse(report["grants_authority"])
