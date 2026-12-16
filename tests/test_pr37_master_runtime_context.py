from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
import tempfile
import unittest
from pathlib import Path

from services.system.msc_master_runtime_context import (
    RuntimeContext, contextual, current_context, reject_body_context,
)
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_cognitive_runtime import CognitiveRuntimeCoordinator
from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore


class MasterRuntimeContextTests(unittest.TestCase):
    def test_immutable_and_no_invented_authority(self):
        context = RuntimeContext.create("cycle")
        with self.assertRaises(FrozenInstanceError):
            context.project = "foreign"
        with self.assertRaises(ValueError):
            replace(context, principal="owner")
        with self.assertRaises(ValueError):
            replace(context, policy_revision="unknown")
        with self.assertRaises(ValueError):
            replace(context, run_id="")
        self.assertFalse(context.receipt()["grants_authority"])
        self.assertFalse(context.receipt()["project_isolation_verified"])
        self.assertFalse(context.receipt()["principal_authenticated"])

    def test_nested_context_inherited_and_replacement_denied(self):
        @contextual("cycle")
        def inner():
            return current_context()
        @contextual("cycle")
        def outer():
            original = current_context()
            self.assertIs(inner(), original)
            with self.assertRaisesRegex(ValueError, "replacement_denied"):
                inner(runtime_context=RuntimeContext.create("cycle"))
            return original
        self.assertIsInstance(outer(), RuntimeContext)
        with self.assertRaises(ValueError):
            current_context()
        with self.assertRaises(ValueError):
            outer(runtime_context={"principal": "owner"})
        with self.assertRaises(ValueError):
            outer(runtime_context=RuntimeContext.create("feedback"))

    def test_concurrent_contexts_and_exception_cleanup(self):
        @contextual("cycle")
        def run():
            return current_context().run_id
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(lambda _: run(), range(20)))
        self.assertEqual(len(set(ids)), 20)
        @contextual("cycle")
        def broken():
            raise RuntimeError("fixture")
        with self.assertRaises(RuntimeError):
            broken()
        with self.assertRaises(ValueError):
            current_context()

    def test_client_metadata_rejected(self):
        with self.assertRaisesRegex(ValueError, "server_generated"):
            reject_body_context({"runtime_context": {"principal": "owner"}})
        reject_body_context({"goal": "fixture"})

    def test_native_coordinator_persists_same_context_and_feedback_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
            logic = LogicRuleStore(root / "logic.sqlite3")
            engine = CognitiveCycleEngine(root / "cycles.sqlite3", fabric, logic)
            runtime = CognitiveRuntimeCoordinator(engine, AttentionFabricStore(root / "attention.sqlite3", fabric))
            ctx = RuntimeContext.create("cycle")
            result = runtime.run(goal="Inspect synthetic context", runtime_context=ctx)
            cycle = result["cycle"]
            self.assertEqual(cycle["runtime_context"], ctx.receipt())
            import json
            with engine._connect() as con:
                stored=json.loads(con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()[0])
            self.assertEqual(stored["runtime_context"],ctx.receipt())
            public=engine.recent(1)[0]
            self.assertTrue(public["raw_history_redacted"])
            self.assertNotIn("runtime_context",public)
            with self.assertRaises(ValueError):
                runtime.run(goal="Denied", runtime_context=RuntimeContext.create("feedback"))
            feedback_ctx = RuntimeContext.create("feedback")
            response = runtime.feedback(cycle_id=cycle["cycle_id"], outcome="fixture", score=0, runtime_context=feedback_ctx)
            self.assertEqual(response["runtime_context"], feedback_ctx.receipt())
            with engine._connect() as con:
                import json
                row = con.execute("SELECT context_json FROM cognitive_feedback_context WHERE feedback_id=?", (response["feedback_id"],)).fetchone()
                self.assertEqual(json.loads(row[0]), feedback_ctx.receipt())
