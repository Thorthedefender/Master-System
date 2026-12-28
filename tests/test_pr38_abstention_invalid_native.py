import unittest
from services.fabric.msc_abstention import native_disposition

class NativeAbstentionDenials(unittest.TestCase):
    def test_malformed_evidence_never_reviewable(self):
        for graph,claims,status in (({"count":False},{"unsupported_applied_keys":[]},"insufficient_verified_evidence"),
              ({"count":0},{"unsupported_applied_keys":None},"insufficient_verified_evidence"),
              ({"count":0},{"unsupported_applied_keys":[]},"unknown"),
              ({"count":0},{"unsupported_applied_keys":{}},"insufficient_verified_evidence"),
              ({},{"unsupported_applied_keys":[]},"insufficient_verified_evidence")):
            r=native_disposition({"prerequisites_unresolved":False},{"planning_score_ceiling":.35,"status":status},graph,claims)
            self.assertEqual(r["disposition"],"abstain")
            self.assertIn("invalid_evidence_status",r["reasons"])
            self.assertFalse(r["external_execution_allowed"])

    def test_known_unresolved_still_abstains(self):
        r=native_disposition({"prerequisites_unresolved":False},
              {"planning_score_ceiling":.35,"status":"unresolved"},{"count":0},{"unsupported_applied_keys":[]})
        self.assertEqual(r["disposition"],"abstain")
        self.assertIn("unresolved_conflicts",r["reasons"])
