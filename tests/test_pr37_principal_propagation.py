import unittest
from services.projects.msc_project_namespace import Scope
from services.system.msc_project_principal import bind_authorized_scope, current_principal, delegated_action


class PrincipalPropagationTests(unittest.TestCase):
    def test_nested_narrowing_and_replacement_denial(self):
        scope = Scope("alpha","alice",frozenset({"read_component","annotate_component"}))
        with bind_authorized_scope(scope,"annotate_component") as outer:
            with delegated_action("annotate_component") as inner:
                self.assertEqual(inner.correlation_id,outer.correlation_id)
                self.assertEqual(inner.principal,"alice")
                for forged in (Scope("beta","alice",inner.actions),
                               Scope("alpha","bob",inner.actions),scope):
                    with self.assertRaises(PermissionError):
                        with bind_authorized_scope(forged,"annotate_component"):
                            self.fail("replacement accepted")
                with self.assertRaises(PermissionError):
                    current_principal("read_component")
                with self.assertRaises(RuntimeError):
                    with delegated_action("annotate_component"):
                        raise RuntimeError("fixture")
                self.assertEqual(current_principal(),inner)
            self.assertEqual(current_principal(),outer)
        with self.assertRaises(PermissionError):
            current_principal()
        with bind_authorized_scope(scope,"read_component") as next_context:
            self.assertNotEqual(outer.correlation_id,next_context.correlation_id)
