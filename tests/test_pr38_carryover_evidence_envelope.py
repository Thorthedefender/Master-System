import unittest
from services.fabric.msc_evidence_envelope import evidence_envelope

class EvidenceReviewTests(unittest.TestCase):
    def test_recorded_values_are_independent_snapshots(self):
        obs={"measurement":{"values":[1,2]}}
        declarations={"fixture":{"mode":"reported"}}
        hypothesis={"proposed":{"measurement":{"values":[9]}},"held":{}}
        envelope=evidence_envelope(obs,declarations,{"trace":[hypothesis]})
        obs["measurement"]["values"].append(3)
        declarations["fixture"]["mode"]="changed"
        hypothesis["proposed"]["measurement"]["values"].append(8)
        self.assertEqual(envelope["observations"][0]["value"],{"values":[1,2]})
        self.assertEqual(envelope["declarations"][0]["value"],{"mode":"reported"})
        self.assertEqual(envelope["hypotheses"][0]["value"],{"values":[9]})
    def test_conflicting_hypotheses_are_not_presented_as_candidates(self):
        result=evidence_envelope({"measurement":2},{"requires_human_approval":True},{
            "trace":[{"proposed":{"measurement":3,"requires_human_approval":False,"new":True},
                      "held":{}}]})
        status={x["key"]:x["status"] for x in result["hypotheses"]}
        self.assertEqual(status,{"measurement":"contested","requires_human_approval":"contested","new":"candidate"})
        self.assertEqual(result["observations"][0]["value"],2)
        self.assertFalse(result["automatic_promotion"])
        self.assertFalse(result["grants_authority"])
        self.assertTrue(all(not x["verified"] for x in result["hypotheses"]))
    def test_same_value_different_type_is_conflict(self):
        result=evidence_envelope({"m":True},{},{"trace":[{"proposed":{"m":1}}]})
        self.assertEqual(result["hypotheses"][0]["status"],"contested")
    def test_malformed_nonfinite_values_held(self):
        for value in (float("nan"),float("inf"),object()):
            with self.subTest(value=type(value)),self.assertRaises(ValueError):
                evidence_envelope({"bad":value},{},{})
    def test_explicit_held_trace_and_legacy_derived(self):
        result=evidence_envelope({}, {}, {"trace":[{"derived":{"candidate":[1]},"held":{"candidate":"fixture"}}]})
        self.assertEqual(result["hypotheses"][0]["status"],"contested")
        self.assertFalse(result["hypotheses"][0]["verified"])
