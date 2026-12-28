import unittest
from services.fabric.msc_context_manifest import build_manifest,bind_preflight,ContextHold

def fixture():
    return dict(goal="synthetic",constraints=["review"],observations={"state":"fixture"},
        memory={"ok":True,"count":1,"items":[{"memory_id":"m","source_kind":"fixture","source_ref":"s"}]},
        world={"snapshot":{"revision":2},"summary":{},"relevant_entities":[{"entity_id":"e","name":"fixture",
               "source_kind":"fixture","source_ref":"s","freshness":{"current_evidence_eligible":True},
               "temporal":{"status":"declared_current","current_context_eligible":True}}],"relevant_relations":[]},
        reasoning={"associations":[]},logical={"evaluation_id":"l","rule_set_projection":{"complete":True,"sha256":"a"*64}},
        memory_available=True,world_available=True,run_id="fixture")

class ManifestShapeTests(unittest.TestCase):
    def test_malformed_lanes_have_typed_hold(self):
        for lane in ("memory","world","reasoning","logical","observations"):
            args=fixture();args[lane]=[]
            with self.subTest(lane=lane),self.assertRaises(ContextHold) as caught:build_manifest(**args)
            self.assertFalse(caught.exception.receipt()["candidate_completed"])
    def test_malformed_world_metadata_held(self):
        for field in ("freshness","temporal"):
            args=fixture();args["world"]["relevant_entities"][0][field]=["bad"]
            with self.subTest(field=field),self.assertRaises(ContextHold):build_manifest(**args)
    def test_conflicting_temporal_metadata_cannot_claim_current(self):
        args=fixture()
        args["world"]["relevant_entities"][0]["temporal"]["current_context_eligible"]=False
        report=build_manifest(**args)
        entity=next(row for row in report["items"] if row["lane"]=="world_entity")
        self.assertEqual(entity["freshness"],"stale_or_unknown")
        self.assertIn("world_evidence_stale",report["gaps"])
        self.assertFalse(report["grants_authority"])
        with bind_preflight({"mode":"explicit_scoped_envelope","explicit_scope_grant_checked":True}),self.assertRaises(ContextHold):
            build_manifest(**args)
