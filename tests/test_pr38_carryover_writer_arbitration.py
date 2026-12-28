import unittest
from services.system.msc_master_write_arbitration import WriterArbiter, WriteConflict, arbitrate_cognitive_write

class WriterArbiterInputTests(unittest.TestCase):
    def test_invalid_revision_does_not_enter(self):
        arbiter=WriterArbiter()
        effects=[]
        for revision in (False,0.0,-1,"0"):
            with self.subTest(revision=revision),self.assertRaises(WriteConflict) as conflict:
                with arbiter.claim("fixture","run",expected_revision=revision):
                    effects.append("unexpected")
            self.assertTrue(conflict.exception.receipt()["mutation_held"])
            self.assertFalse(conflict.exception.receipt()["grants_authority"])
        self.assertEqual(effects,[])
        self.assertEqual(arbiter.revision("fixture"),0)
    def test_invalid_run_and_stale_unknown_scope_do_not_allocate(self):
        arbiter=WriterArbiter()
        for i in range(25):
            self.assertEqual(arbiter.revision(f"fixture-{i}"),0)
            with self.assertRaises(WriteConflict):
                with arbiter.claim(f"fixture-{i}","run",expected_revision=1):pass
        with self.assertRaises(WriteConflict):
            with arbiter.claim("fixture","",expected_revision=0):pass
        self.assertEqual(arbiter._states,{})
    def test_deferred_guard_not_claimed_as_synchronous(self):
        async def coroutine(self):pass
        def generator(self):yield 1
        async def async_generator(self):yield 1
        for fn in (coroutine,generator,async_generator):
            with self.subTest(fn=fn.__name__),self.assertRaises(ValueError):
                arbitrate_cognitive_write(fn)
