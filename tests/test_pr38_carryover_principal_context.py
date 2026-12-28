import unittest
from concurrent.futures import ThreadPoolExecutor
from services.projects.msc_project_namespace import Scope
from services.system.msc_project_principal import bind_authorized_scope,current_principal,delegated_action

class PrincipalContextReviewTests(unittest.TestCase):
    def test_mutable_scope_is_not_bound(self):
        scope=Scope("fixture","reviewer",{"read_component"})
        with self.assertRaises(PermissionError):
            with bind_authorized_scope(scope,"read_component"):
                self.fail("mutable metadata entered")
        with self.assertRaises(PermissionError):current_principal()
    def test_invalid_identity_and_action_metadata_hold(self):
        for scope in (Scope("","reviewer",frozenset({"read_component"})),
                      Scope("fixture","not a bounded id",frozenset({"read_component"})),
                      Scope("fixture","reviewer",frozenset({"read_component",1}))):
            with self.subTest(scope=scope),self.assertRaises(PermissionError):
                with bind_authorized_scope(scope,"read_component"):pass
    def test_worker_has_no_implicit_principal_and_parent_restores(self):
        scope=Scope("fixture","reviewer",frozenset({"read_component","annotate_component"}))
        def isolated_worker():
            with self.assertRaises(PermissionError):current_principal()
        with bind_authorized_scope(scope,"read_component") as outer:
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(isolated_worker).result()
            with delegated_action("read_component") as narrowed:
                self.assertEqual(narrowed.correlation_id,outer.correlation_id)
                with self.assertRaises(PermissionError):current_principal("annotate_component")
            self.assertEqual(current_principal(),outer)
        with self.assertRaises(PermissionError):current_principal()
