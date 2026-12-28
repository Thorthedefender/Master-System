import unittest
from test_pr37_context_authority_boundary import fixture
from services.fabric.msc_context_authority_boundary import assess,strip_controls,CONTROL_KEYS

class ContextBoundaryDenials(unittest.TestCase):
    def test_malformed_context_lanes_never_report_clear(self):
        for changes in ({"memory":{"items":{}}},{"world":{"relevant_entities":None}},
                         {"logical":{"trace":{}}},{"observations":[]}):
            with self.assertRaisesRegex(ValueError,"invalid_context_authority_projection"):
                assess(**fixture(**changes))

    def test_non_json_and_deep_context_are_held(self):
        for value in ({"value":(1,2)},{"value":float("nan")},{1:"value"}):
            with self.assertRaisesRegex(ValueError,"invalid_context_authority_projection"):
                strip_controls(value)
        deep={}
        for _ in range(80):
            deep={"child":deep}
        with self.assertRaisesRegex(ValueError,"context_authority_depth_budget"):
            strip_controls(deep)

    def test_control_catalog_immutable(self):
        self.assertIsInstance(CONTROL_KEYS,frozenset)
