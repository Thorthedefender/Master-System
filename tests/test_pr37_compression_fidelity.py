import base64
import copy
import unittest
import zlib
from services.fabric.msc_context_compression import compress_context,verify_context,source_projection,preview_reference,MAX_RAW

def golden():
    return {"cycle_id":"cycle-1","runtime_context":{"run_id":"run-1"},"goal":"review deployment",
            "observations":{"healthy":False,"unknown":None,"number":1,"text":"not approved"},
            "constraints":["Do not deploy","Preserve rollback"],
            "memory_recall":{"items":[{"memory_id":"m","content":"Do not deploy. "+("Uncertain. "*800),
                "source_ref":"source-7","confidence":0.2}]},"world_context":{"relevant_entities":[{"entity_id":"w",
                "state":{"healthy":False},"freshness":{"current_evidence_eligible":False}}]},
            "associative_reasoning":{"associations":[]},"evidence":{"hypotheses":[{"status":"contested","value":True}]},
            "context_manifest":{"items":[{"reference":"m","origin":"fixture","revision":None}],"gaps":["revision_unverified"]},
            "context_budget":{"omitted":{"memory":{"byte_budget":1}}},"identity_grounding":{"confirmed_bindings":[]},
            "relationship_grounding":{"accepted_scoped_edges":[]},"contradiction_graph":{"disagreements":[]},"uncertainty":{"status":"unknown"},"risks":["uncertain"],"confidence":0.2}

class CompressionTests(unittest.TestCase):
    def test_golden_round_trip_preserves_negation_types_sources_and_uncertainty(self):
        cycle=golden()
        bundle=compress_context(cycle)
        self.assertLess(bundle["encoded_bytes"],bundle["source_bytes"])
        self.assertEqual(verify_context(cycle,bundle),source_projection(cycle))

    def test_changed_negation_or_source_or_uncertainty_held(self):
        for mutate in (lambda c:c["observations"].update(healthy=True),
                       lambda c:c["memory_recall"]["items"][0].update(source_ref="other"),
                       lambda c:c["context_manifest"]["gaps"].clear(),
                       lambda c:c["constraints"].pop()):
            cycle=golden()
            bundle=compress_context(cycle)
            mutate(cycle)
            with self.assertRaises(ValueError):
                verify_context(cycle,bundle)

    def test_trailing_stream_and_expansion_budget_hold(self):
        cycle=golden()
        bundle=compress_context(cycle)
        for raw in (base64.b64decode(bundle["payload"])+zlib.compress(b"extra"),zlib.compress(b"x"*(MAX_RAW+1))):
            changed={**bundle,"payload":base64.b64encode(raw).decode("ascii")}
            changed["encoded_bytes"]=len(changed["payload"])
            with self.assertRaises(ValueError):
                verify_context(cycle,changed)

    def test_preview_is_reference_not_replacement(self):
        record=golden()["memory_recall"]["items"][0]
        ref=preview_reference(record,"cycle-1","memory")
        self.assertEqual(ref["reference"],"m")
        self.assertTrue(ref["display_preview_only"])
        self.assertNotEqual(ref["source_projection_sha256"],preview_reference({**record,"content":"approved"},"cycle-1","memory")["source_projection_sha256"])
