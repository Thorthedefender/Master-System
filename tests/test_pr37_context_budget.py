import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.fabric.msc_context_budget import ContextBudget,canonical,allocate_memory,allocate_world,allocate_associations
from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.system.msc_master_runtime_context import contextual

class ContextBudgetTests(unittest.TestCase):
    def test_mandatory_constraints_preserved_under_optional_pressure(self):
        constraints=["must preserve "+str(i)+" "+"x"*900 for i in range(32)]
        goal="fixture"
        observations={"nested":{"a":{"b":{"c":{"d":{"e":"exact"}}}}}}
        budget=ContextBudget(goal,observations,constraints,limit=40000)
        memory={"items":[{"memory_id":str(i),"content":"x"*8000,"confidence":1,"retrieval_score":1} for i in range(10)]}
        selected=allocate_memory(budget,memory)
        allocate_world(budget,{"relevant_entities":[{"state":"x"*50000}]})
        allocate_associations(budget,{"associations":[{"content":"x"*50000,"score":1}]})
        report=budget.receipt()
        self.assertTrue(report["all_mandatory_retained"])
        self.assertEqual(report["constraint_count"],32)
        self.assertEqual(budget.payload["constraints"],constraints)
        self.assertEqual(budget.payload["observations"],observations)
        self.assertLessEqual(report["allocated_bytes"],40000)
        self.assertEqual(selected["count"],1)
        self.assertGreater(report["omitted"]["memory"]["byte_budget"],0)
        self.assertFalse(report["constraints_satisfied_verified"])

    def test_mandatory_overflow_fails_without_selection(self):
        with self.assertRaisesRegex(ValueError,"mandatory_context_budget_exceeded"):
            ContextBudget("fixture",{},["x"*100],limit=32)

    def test_deterministic_whole_record_selection(self):
        def run():
            b=ContextBudget("goal",{},["mandatory"],limit=400)
            b.select("memory",[{"id":"large","content":"x"*500},{"id":"small","content":"ok"}])
            b.select("world",[])
            b.select("association",[])
            return b.payload,b.receipt()
        first,receipt=run()
        self.assertEqual((first,receipt),run())
        self.assertEqual(first["memory"],[{"id":"small","content":"ok"}])
        self.assertEqual(receipt["omitted"]["memory"]["byte_budget"],1)

    def test_native_attention_retains_all_constraints_and_deep_observations(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=AttentionFabricStore(Path(tmp)/"attention.sqlite3")
            constraints=["must "+str(i) for i in range(32)]
            observations={"a":{"b":{"c":{"d":{"e":{"f":"exact"}}}}}}
            @contextual("cycle")
            def run():
                return store.focus_run(cycle_id="fixture",goal="goal",observations=observations,constraints=constraints,confidence=.5)
            result=run()
            self.assertEqual(result["constraints"],constraints)
            self.assertEqual(result["observations"],observations)
            self.assertEqual(len([x for x in result["items"] if x["item_type"]=="constraint"]),32)

    def test_mutated_mandatory_projection_is_held(self):
        budget=ContextBudget("goal",{},["must retain"])
        budget.payload["constraints"].clear()
        for lane in ("memory","world","association"):
            budget.select(lane,[])
        with self.assertRaisesRegex(ValueError,"mandatory_context_budget_violation"):
            budget.receipt()
