"""PR37-016: existing local data-store revision fences, no connected effects."""
import ast
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.fabric.msc_world_model import WorldModelStore, StateRevisionConflict

ROOT=Path(__file__).resolve().parents[1]


class RevisionFenceClosureTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"world.db"
        self.world=WorldModelStore(self.path)
        self.assertIsNone(self.world.fabric)
        self.assertIsNone(self.world.memory)

    def snapshot(self):
        with closing(self.world._connect()) as con:
            return tuple(tuple(tuple(row) for row in con.execute(f"SELECT * FROM {table} ORDER BY 1"))
                         for table in ("world_entities","world_relations","world_predictions","world_events",
                                       "world_snapshot_revision","world_subscription_feed"))

    def test_stale_observation_cannot_replace_current_record_or_create_event(self):
        first=self.world.observe(kind="fixture",name="a",state={"value":1},expected_revision=0)
        prior=first["revision"]["after"]
        other=WorldModelStore(self.path)
        second=other.observe(kind="fixture",name="a",state={"value":2},expected_revision=prior)
        before=self.snapshot()
        self.assertEqual(second["revision"]["before"],prior)
        self.assertGreater(second["revision"]["after"],prior)
        self.assertFalse(second["revision"]["grants_authority"])
        with self.assertRaises(StateRevisionConflict):
            self.world.observe(kind="fixture",name="a",state={"value":3},expected_revision=prior)
        self.assertEqual(self.snapshot(),before)
        self.assertFalse(self.world.revision_matches(prior))

    def test_stale_relation_and_prediction_creation_leave_existing_data_intact(self):
        a=self.world.observe(kind="fixture",name="a",state={})["entity"]["entity_id"]
        b=self.world.observe(kind="fixture",name="b",state={})
        prior=b["revision"]["after"]
        self.world.observe(kind="fixture",name="c",state={})
        before=self.snapshot()
        for op in (lambda:self.world.relate(source_id=a,predicate="linked",target_id=b["entity"]["entity_id"],expected_revision=prior),
                   lambda:self.world.predict(subject="fixture",expected={"status":1},expected_revision=prior)):
            with self.assertRaises(StateRevisionConflict):
                op()
            self.assertEqual(self.snapshot(),before)

    def test_invalid_revision_types_hold_before_data_changes(self):
        before=self.snapshot()
        for value in (True,False,-1,1.0,"1"):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.world.observe(kind="fixture",name="a",state={},expected_revision=value)
            self.assertEqual(self.snapshot(),before)

    def test_insert_event_fault_rolls_back_entity_and_revision(self):
        before=self.snapshot()
        with closing(self.world._connect()) as con,con:
            con.execute("CREATE TRIGGER reject_fixture_event BEFORE INSERT ON world_events "
                        "BEGIN SELECT RAISE(ABORT,'fixture fault'); END")
        with self.assertRaises(sqlite3.Error):
            self.world.observe(kind="fixture",name="a",state={"value":1},expected_revision=0)
        self.assertEqual(self.snapshot(),before)
        self.assertTrue(WorldModelStore(self.path).revision_matches(0))

    def test_source_conflict_mapping_and_declared_mutation_fences_only(self):
        store=ast.parse((ROOT/"services/fabric/msc_world_model.py").read_text())
        for name in ("observe","relate","predict","resolve_prediction"):
            fn=next(n for n in ast.walk(store) if isinstance(n,ast.FunctionDef) and n.name==name)
            self.assertTrue(any(isinstance(n,ast.Call) and ast.unparse(n.func)=="self._begin_revision_write"
                                for n in ast.walk(fn)))
        native=ast.parse((ROOT/"server_integrated.py").read_text())
        handler=next(n for n in ast.walk(native) if isinstance(n,ast.ExceptHandler)
                     and n.type is not None and ast.unparse(n.type)=="StateRevisionConflict")
        self.assertIn("409",ast.unparse(handler))
        self.assertIn("receipt()",ast.unparse(handler))


if __name__=="__main__":
    unittest.main()
