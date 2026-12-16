import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.fabric.msc_context_manifest import build_manifest,bind_preflight,ContextHold,explicit_scope
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore

EXPLICIT={"mode":"explicit_scoped_envelope","explicit_scope_grant_checked":True}

def fixture():
    return dict(goal="fixture",constraints=["review"],observations={"state":"reported"},
        memory={"ok":True,"count":1,"items":[{"memory_id":"m","source_kind":"fixture","source_ref":"s","retrieval_score":0.7}]},
        world={"snapshot":{"revision":2},"summary":{},"relevant_entities":[{"entity_id":"e","name":"fixture",
               "source_kind":"fixture","source_ref":"s","freshness":{"current_evidence_eligible":True}}],
               "relevant_relations":[]},
        reasoning={"associations":[]},logical={"evaluation_id":"l","rule_set_projection":{"complete":True,"sha256":"a"*64}},
        memory_available=True,world_available=True,run_id="fixture")

class ContextManifestTests(unittest.TestCase):
    def test_manifest_provenance_is_not_authorization(self):
        with bind_preflight(EXPLICIT):
            result=build_manifest(**fixture())
        self.assertFalse(explicit_scope())
        self.assertTrue(result["scope_admission_checked"])
        self.assertFalse(result["source_grants_verified"])
        self.assertFalse(result["complete_evidence_verified"])
        entity=next(r for r in result["items"] if r["lane"]=="world_entity")
        self.assertEqual(entity["revision"]["value"],2)
        self.assertEqual(len(entity["observed_projection_sha256"]),64)
        self.assertEqual(len(entity["source_reference_sha256"]),64)
        self.assertNotIn("reported",repr(result))

    def test_missing_required_source_holds_explicit_only(self):
        args=fixture()
        args["memory"]={"ok":True,"count":0,"items":[]}
        self.assertIn("memory_evidence_missing",build_manifest(**args)["gaps"])
        with bind_preflight(EXPLICIT),self.assertRaises(ContextHold) as exc:
            build_manifest(**args)
        self.assertFalse(exc.exception.receipt()["candidate_completed"])

    def test_missing_origin_or_stale_world_holds(self):
        for change in ("origin","stale"):
            args=fixture()
            item=args["world"]["relevant_entities"][0]
            if change=="origin": item["source_ref"]=None
            else: item["freshness"]["current_evidence_eligible"]=False
            with bind_preflight(EXPLICIT),self.assertRaises(ContextHold):
                build_manifest(**args)

    def test_bad_count_never_silently_truncated(self):
        args=fixture()
        args["memory"]["count"]=2
        with self.assertRaises(ContextHold): build_manifest(**args)

    def test_native_missing_source_leaves_incomplete_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            engine=CognitiveCycleEngine(root/"cycles.sqlite3",ExpandedCognitiveFabricStore(root/"fabric.sqlite3"),LogicRuleStore(root/"logic.sqlite3"))
            with bind_preflight(EXPLICIT),patch.object(engine.fabric,"pulse") as pulse:
                with self.assertRaises(ContextHold):
                    engine.run(goal="fixture",observations={"x":1})
                pulse.assert_not_called()
            self.assertEqual(engine.state()["summary"]["cycles"],0)
            self.assertEqual(engine.state()["cognitive_stage_receipts"][0]["status"],"incomplete")

    def test_native_legacy_manifest_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            engine=CognitiveCycleEngine(root/"cycles.sqlite3",ExpandedCognitiveFabricStore(root/"fabric.sqlite3"),LogicRuleStore(root/"logic.sqlite3"))
            cycle=engine.run(goal="fixture")["cycle"]
            import json
            with engine._connect() as con:
                stored=json.loads(con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()[0])
            self.assertEqual(stored["context_manifest"],cycle["context_manifest"])
            public=engine.recent()[0]
            self.assertTrue(public["raw_history_redacted"])
            self.assertNotIn("context_manifest",public)
            self.assertFalse(cycle["context_manifest"]["source_grants_verified"])
