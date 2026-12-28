import copy
import unittest
from test_pr37_structured_inference import fixture
from services.fabric.msc_structured_inference import build,deserialize
from services.fabric.msc_context_budget import canonical

class StructuredInferenceDenials(unittest.TestCase):
    def test_duplicate_observations_or_hypotheses_held(self):
        for lane in ("reported_observations","hypotheses"):
            r=build(fixture())
            r[lane].append(copy.deepcopy(r[lane][0]))
            with self.assertRaisesRegex(ValueError,"structured_inference_contract_invalid"):
                deserialize(canonical(r))

    def test_excessive_action_text_held(self):
        r=build(fixture())
        r["next_actions"][0]["text"]="x"*4001
        with self.assertRaisesRegex(ValueError,"structured_inference_contract_invalid"):
            deserialize(canonical(r))

    def test_unknown_uncertainty_disposition_held(self):
        r=build(fixture())
        r["uncertainty"]["status"]="unknown"
        with self.assertRaisesRegex(ValueError,"structured_inference_contract_invalid"):
            deserialize(canonical(r))
