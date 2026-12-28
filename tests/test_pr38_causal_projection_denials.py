import unittest
from test_pr37_causal_guard import logic
from services.fabric.msc_causal_guard import assess,strip_claims

class CausalProjectionDenials(unittest.TestCase):
    def test_non_json_projection_is_held(self):
        for value in ({"data":({"cause":True},)},{1:"invalid"},{"value":float("nan")}):
            with self.assertRaisesRegex(ValueError,"invalid_causal_projection"):
                strip_claims(value)

    def test_malformed_report_collection_is_held(self):
        for logical,world in (({"trace":{}},{}),(logic(),{"relevant_entities":{}}),
                              ({"trace":[None]},{})):
            with self.assertRaisesRegex(ValueError,"invalid_causal_projection"):
                assess({},logical,world)

    def test_deep_projection_is_bounded(self):
        value={}
        for _ in range(80):
            value={"child":value}
        with self.assertRaisesRegex(ValueError,"causal_guard_depth_budget"):
            strip_claims(value)
