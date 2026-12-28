"""PR37-057 synthetic scope and relationship hold regressions."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_technical_relationships import authorize_technical,declare,retire,graph_page,graph_walk
from services.fabric.msc_relationship_grounding import split_relationship_claims,relationship_key,hold_legacy_edges
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_logic_rules import LogicRuleStore

TOKEN="fixture-relationship-grounding-"+"x"*32

def declaration(occ,left="a",right="b",revision="v1",**options):
    return {"source_id":"manifest","occurrence_id":occ,"source_revision":revision,
            "predicate":"depends_on","from_id":left,"to_id":right,**options}

class RelationshipGroundingTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.store=HumanIdentityStore(self.root/"identity.sqlite3")

    def scope(self,*items):
        grant={"token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),"project":"fixture",
               "principal":"reviewer","actions":["declare","view_graph","withdraw"],
               "endpoints":[{"endpoint_id":i,"kind":"service"} for i in ("a","b","c")],
               "declarations":[{**d,"permission_ref":"fixture-permission"} for d in items]}
        with patch.dict(os.environ,{"MSC_TECHNICAL_RELATIONSHIP_GRANTS":json.dumps([grant])}):
            return authorize_technical("Bearer "+TOKEN,"fixture")

    def add(self,scope,body):
        return declare(self.store,scope,{**body,"confirm":True})

    def test_direct_declarations_keep_lineage_and_uncertainty(self):
        a,b=declaration("one"),declaration("two","b","c")
        scope=self.scope(a,b)
        self.add(scope,a)
        self.add(scope,b)
        rows=graph_page(self.store,scope)["items"]
        self.assertEqual({(r["from_id"],r["to_id"]) for r in rows},{("a","b"),("b","c")})
        for row in rows:
            self.assertEqual(row["grounding"]["status"],"accepted_declared_edge")
            self.assertFalse(row["grounding"]["source_truth_verified"])
            self.assertEqual(row["provenance"][0]["source_revision"],"v1")
        walk=graph_walk(self.store,scope,"a")["items"]
        self.assertEqual(len(walk),2)
        self.assertTrue(all(r["provenance"] for r in walk))

    def test_withdrawn_edge_not_resurrected(self):
        body=declaration("one")
        scope=self.scope(body)
        self.add(scope,body)
        retire(self.store,scope,{**{k:body[k] for k in ("source_id","occurrence_id","source_revision")},
                                 "action":"withdraw","confirm":True})
        self.assertEqual(graph_page(self.store,scope)["items"],[])
        with self.store.connect() as con:
            con.execute("UPDATE technical_relationship_assertion SET status='active',reason='declared_positive'")
        self.assertEqual(graph_page(self.store,scope)["items"],[])

    def test_conflicting_revision_holds_narrow_scope(self):
        a,b=declaration("one"),declaration("one","a","c",revision="v2")
        scope=self.scope(a,b)
        self.add(scope,a)
        self.assertEqual(self.add(scope,b)["status"],"held")
        self.assertEqual(graph_page(self.store,self.scope(a))["items"],[])

    def test_negative_not_promoted(self):
        a=declaration("one",polarity="negative")
        scope=self.scope(a)
        self.add(scope,a)
        with self.store.connect() as con:
            con.execute("UPDATE technical_relationship_assertion SET status='active',reason='declared_positive'")
        self.assertEqual(graph_page(self.store,scope)["items"],[])

    def test_unreviewed_world_edges_never_accepted(self):
        engine=object.__new__(CognitiveCycleEngine)
        class World:
            def state(self,limit):
                def entity(ref):
                    return {"entity_id":ref,"name":"rollback","kind":"service","state":{},"salience":1,
                            "freshness":{"current_evidence_eligible":True}}
                return {"entities":[entity("a"),entity("b")],"relations":[
                    {"source_id":"a","target_id":"b","predicate":"depends_on",
                     "freshness":{"current_evidence_eligible":True},"confidence":1.0}],"summary":{}}
        engine.world=World()
        report=engine._world_context("rollback",{})
        self.assertEqual(len(report["relevant_entities"]),2)
        self.assertEqual(report["relevant_relations"],[])
        self.assertEqual(report["relationship_grounding"]["candidate_edges_held"],1)

    def test_structured_claims_and_rules_not_promoted(self):
        clean,receipt=split_relationship_claims({"relationship":"confirmed","nested":{"depends_on":"b","risk":"high"}})
        self.assertEqual(clean,{"nested":{"risk":"high"}})
        self.assertEqual(receipt["held_claim_count"],2)
        self.assertEqual(receipt["accepted_scoped_edges"],[])
        logic=LogicRuleStore(self.root/"logic.sqlite3")
        logic.create_rule(name="fixture",when=[{"fact":"fixture","op":"eq","value":True}],
                          then={"confirmed_relationship":"a-b","fixture_result":"candidate"})
        result=logic.evaluate({"fixture":True},blocked_key=relationship_key)
        self.assertNotIn("confirmed_relationship",result["facts"])
        self.assertEqual(result["facts"]["fixture_result"],"candidate")
