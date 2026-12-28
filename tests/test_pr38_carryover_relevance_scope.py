import unittest
from services.fabric.msc_context_relevance import scope_allowed,overlap,measure

class RelevanceScopeMetadataTests(unittest.TestCase):
    def test_nested_scope_markers_are_exclusion_only(self):
        for record in ({"metadata":{"project_id":"fixture-other"}},
                       {"provenance":{"nested":[{"tenant_id":"other"}]}},
                       {"scope":"fixture-other"},
                       {"state":{"metadata":{"tags":["private"]}}}):
            with self.subTest(record=record):self.assertFalse(scope_allowed(record))
        self.assertTrue(scope_allowed({"metadata":{"kind":"fixture"},"tags":["deployment"]}))
    def test_bounded_traversal_and_unknown_shape(self):
        self.assertFalse(scope_allowed({"metadata":[None]*4097}))
        self.assertFalse(scope_allowed({"metadata":"unknown encoded metadata"}))
        self.assertFalse(scope_allowed({"state":{"tags":[123]}}))
    def test_synthetic_labeled_selection_does_not_claim_grant(self):
        records={"relevant":{"content":"rollback deployment"},
                 "irrelevant":{"content":"gardening"},
                 "foreign":{"content":"rollback deployment","metadata":{"project_id":"fixture-other"}},
                 "restricted":{"content":"rollback deployment","provenance":{"tags":["restricted"]}}}
        baseline=measure(records,["relevant"],["foreign","restricted"])
        chosen=[key for key,row in records.items() if scope_allowed(row) and overlap("rollback deployment",row)>0]
        result=measure(chosen,["relevant"],["foreign","restricted"])
        self.assertEqual(baseline["unauthorized_selected"],2)
        self.assertEqual(result,{"precision":1.0,"recall":1.0,"unauthorized_selected":0,"selected":1})
