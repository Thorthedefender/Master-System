import unittest
from services.fabric.msc_contradiction_graph import build_graph
from services.fabric.msc_evidence_envelope import evidence_envelope

class ContradictionSnapshotTests(unittest.TestCase):
    def test_conflicting_values_and_origins_are_detached(self):
        evidence={"observations":[{"key":"review","value":{"status":"uncertain"}}],
                  "declarations":[{"key":"review","value":{"status":"reported"}}],"hypotheses":[]}
        graph=build_graph(evidence,{})
        evidence["observations"][0]["value"]["status"]="rewritten"
        row=graph["disagreements"][0]
        self.assertEqual({x["value"]["status"] for x in row["candidates"]},{"uncertain","reported"})
        row["candidates"][0]["value"]["status"]="modified"
        self.assertNotEqual(evidence["declarations"][0]["value"]["status"],"modified")

    def test_malformed_projection_is_held_not_complete(self):
        for evidence,world in (
            ({"observations":{},"declarations":[],"hypotheses":[]},{}),
            ({"observations":[{}],"declarations":[],"hypotheses":[]},{}),
            ({"observations":[],"declarations":[],"hypotheses":[]},{"relevant_entities":{}}),
            ({"observations":[],"declarations":[],"hypotheses":[]},{"relevant_entities":[{"entity_id":"e","state":{},"freshness":[]}]})):
            with self.assertRaisesRegex(ValueError,"invalid_claim_projection"):
                build_graph(evidence,world)

    def test_world_conflict_keeps_both_references_without_authority(self):
        world={"snapshot":{"revision":4},"relevant_entities":[
          {"entity_id":"same","state":{"state":False},"source_ref":"a"},
          {"entity_id":"same","state":{"state":True},"source_ref":"b"}]}
        graph=build_graph(evidence_envelope({}, {}, {"trace":[]}),world)
        row=graph["disagreements"][0]
        self.assertEqual({c["origin"]["source_ref"] for c in row["candidates"]},{"a","b"})
        self.assertEqual(row["status"],"unresolved")
        self.assertIsNone(row["winner"])
        self.assertFalse(row["grants_authority"])
