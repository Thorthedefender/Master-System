import threading
import tempfile
import unittest
from pathlib import Path

from services.system.msc_master_runtime_context import contextual
from services.system.msc_master_write_arbitration import (
    WriterArbiter, WriteConflict, arbitrate_cognitive_write,
)


class WriterArbitrationTests(unittest.TestCase):
    def test_revision_nested_and_exception_invalidation(self):
        arbiter = WriterArbiter()
        with self.assertRaisesRegex(RuntimeError, "fixture"):
            with arbiter.claim("scope", "a", expected_revision=0):
                with arbiter.claim("scope", "a", expected_revision=0):
                    self.assertEqual(arbiter.revision("scope"), 0)
                raise RuntimeError("fixture")
        self.assertEqual(arbiter.revision("scope"), 1)
        with self.assertRaises(WriteConflict) as conflict:
            with arbiter.claim("scope", "b", expected_revision=0):
                self.fail("stale owner entered")
        self.assertEqual(conflict.exception.receipt()["reason"], "stale_writer_revision")
        with arbiter.claim("scope", "b", expected_revision=1):
            pass

    def test_two_native_path_claimants_only_one_enters(self):
        entered = threading.Event()
        release = threading.Event()
        effects = []
        errors = []
        class Writer:
            def __init__(self, path):
                self.db_path = path
            @contextual("cycle")
            @arbitrate_cognitive_write
            def run(self):
                entered.set()
                if not release.wait(3):
                    raise RuntimeError("fixture timeout")
                effects.append("candidate_write")
            @contextual("feedback")
            @arbitrate_cognitive_write
            def feedback(self):
                effects.append("feedback_write")

        with tempfile.TemporaryDirectory() as tmp:
            a, b = Writer(Path(tmp) / "cycles.db"), Writer(Path(tmp) / "cycles.db")
            def first():
                try:
                    a.run()
                except Exception as exc:
                    errors.append(exc)
            thread = threading.Thread(target=first)
            thread.start()
            try:
                self.assertTrue(entered.wait(1))
                with self.assertRaises(WriteConflict) as conflict:
                    b.feedback()
                self.assertTrue(conflict.exception.receipt()["mutation_held"])
                self.assertEqual(effects, [])
            finally:
                release.set()
                thread.join(4)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(effects, ["candidate_write"])
            b.feedback()
            self.assertEqual(effects, ["candidate_write", "feedback_write"])
