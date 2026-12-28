"""Labeled synthetic baseline vs native context retrieval, PR37-054."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.fabric.msc_context_relevance import measure,scope_allowed,overlap
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_memory_fabric import MemoryFabricStore

class ContextRelevanceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.fabric=ExpandedCognitiveFabricStore(root/"fabric.sqlite3")
        self.memory=MemoryFabricStore(root/"memory.sqlite3",self.fabric)
        self.engine=CognitiveCycleEngine(root/"cycles.sqlite3",self.fabric,LogicRuleStore(root/"logic.sqlite3"),self.memory)

    def test_native_memory_labeled_precision_recall(self):
        labels={}
        for name,content,tags,person in (
            ("relevant","rollback deployment",[],None),
            ("irrelevant","orchids garden",[],None),
            ("foreign","rollback deployment",["project:foreign"],None),
            ("personal","rollback deployment",[],"person-fixture")):
            item=self.memory.encode(kind="semantic",subject=name,content=content,tags=tags,
                                    importance=1,confidence=1,person_ref=person)["memory"]
            labels[name]=item["memory_id"]
        base=self.memory.recall(query="rollback deployment",limit=10,touch=False)
        before=measure([r["memory_id"] for r in base["items"]],[labels["relevant"]],[labels["foreign"],labels["personal"]])
        cycle=self.engine.run(goal="rollback deployment")["cycle"]
        after=measure([r["memory_id"] for r in cycle["memory_recall"]["items"]],[labels["relevant"]],[labels["foreign"],labels["personal"]])
        self.assertEqual(before,{"precision":0.25,"recall":1.0,"unauthorized_selected":2,"selected":4})
        self.assertEqual(after,{"precision":1.0,"recall":1.0,"unauthorized_selected":0,"selected":1})
        self.assertEqual(self.memory.get(labels["foreign"])["access_count"],0)
        self.assertEqual(self.memory.get(labels["irrelevant"])["access_count"],0)

    def test_association_excludes_importance_and_foreign_markers(self):
        for subject,content,tags in (("relevant","rollback deployment",[]),
                                      ("irrelevant","orchid flowers",[]),
                                      ("foreign","rollback deployment",["project:foreign"])):
            self.fabric.learn(subject=subject,content=content,tags=tags,importance=1)
        baseline=self.fabric.reason(goal="rollback deployment",limit=10)["reasoning"]
        strict=self.fabric.reason(goal="rollback deployment",limit=10,context_goal="rollback deployment")["reasoning"]
        self.assertEqual(measure([x["subject"] for x in baseline["associations"]],["relevant"],["foreign"])["unauthorized_selected"],1)
        self.assertEqual(measure([x["subject"] for x in strict["associations"]],["relevant"],["foreign"]),
                         {"precision":1.0,"recall":1.0,"unauthorized_selected":0,"selected":1})

    def test_world_no_fallback_and_no_cross_scope_relation(self):
        def entity(ref,name,state):
            return {"entity_id":ref,"name":name,"state":state,"kind":"fixture","salience":1,
                    "freshness":{"current_evidence_eligible":True}}
        world={"summary":{},"entities":[entity("a","rollback",{}),entity("b","orchid",{}),
                entity("c","rollback",{"project_id":"foreign"})],
               "relations":[{"source_id":"a","target_id":"c","predicate":"related",
                             "freshness":{"current_evidence_eligible":True}}]}
        with patch.object(self.engine.world,"state",return_value=world):
            result=self.engine._world_context("rollback",{})
            self.assertEqual([x["entity_id"] for x in result["relevant_entities"]],["a"])
            self.assertEqual(result["relevant_relations"],[])
            self.assertEqual(self.engine._world_context("unmatched",{})["relevant_entities"],[])

    def test_scope_markers_are_denial_not_grants(self):
        for record in ({"tags":["project:foreign"]},{"person_ref":"someone"},{"session_ref":"s"},
                       {"state":{"nested":{"tenant_id":"x"}}},{"source_kind":"project-scoped"},
                       {"tags":["private"]}):
            self.assertFalse(scope_allowed(record))
        self.assertTrue(scope_allowed({"tags":["deployment"],"source_kind":"fixture"}))
        self.assertEqual(overlap("the and",{"content":"the and deployment"}),0)
        self.assertEqual(overlap("rollback",{"content":"orchid"}),0)
