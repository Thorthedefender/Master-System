from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
import unittest
from services.system.msc_master_runtime_context import (
    RuntimeContext, contextual, current_context, validate_recorded_receipt,
    reject_body_context,
)

class RuntimeContextReviewTests(unittest.TestCase):
    def test_complete_receipt_is_not_execution_binding(self):
        receipt=RuntimeContext.create("cycle").receipt()
        self.assertTrue(validate_recorded_receipt(receipt))
        with self.assertRaises(ValueError):current_context()
        for key in receipt:
            incomplete={k:v for k,v in receipt.items() if k!=key}
            with self.subTest(key=key),self.assertRaises(ValueError):
                validate_recorded_receipt(incomplete)
    def test_recorded_authority_cannot_be_asserted(self):
        receipt=RuntimeContext.create("feedback").receipt()
        for updates in ({"grants_authority":True},{"principal_authenticated":0},
                        {"project_isolation_verified":True},{"revision_kind":"other"},
                        {"project":"foreign"},{"component_revision":"unknown"},{"extra":"field"}):
            with self.subTest(updates=updates),self.assertRaises(ValueError):
                validate_recorded_receipt(dict(receipt,**updates))
    def test_metadata_exact_types(self):
        class Equivalent(str):pass
        context=RuntimeContext.create("cycle")
        for field in ("project","principal","policy_revision","component_revision","schema"):
            with self.subTest(field=field),self.assertRaises(ValueError):
                replace(context,**{field:Equivalent(getattr(context,field))})
    def test_deferred_function_not_bound_as_synchronous(self):
        async def coroutine(): pass
        def generator(): yield 1
        async def async_generator(): yield 1
        for fn in (coroutine,generator,async_generator):
            with self.subTest(fn=fn.__name__),self.assertRaises(ValueError):
                contextual("cycle")(fn)
    def test_nested_rejected_before_fixture_effect(self):
        effects=[]
        @contextual("cycle")
        def inner():effects.append("fixture")
        @contextual("cycle")
        def outer():
            with self.assertRaises(ValueError):
                inner(runtime_context=RuntimeContext.create("feedback"))
            self.assertFalse(effects)
            validate_recorded_receipt(current_context().receipt())
            inner()
        outer()
        self.assertEqual(effects,["fixture"])
    def test_thread_and_exception_boundaries(self):
        @contextual("cycle")
        def worker():
            return current_context().run_id
        with ThreadPoolExecutor(max_workers=3) as pool:
            self.assertEqual(len(set(pool.map(lambda _:worker(),range(15)))),15)
        @contextual("feedback")
        def fail():raise RuntimeError("fixture")
        with self.assertRaises(RuntimeError):fail()
        with self.assertRaises(ValueError):current_context()
        with self.assertRaises(ValueError):reject_body_context({"runtime_context":RuntimeContext.create("cycle").receipt()})
