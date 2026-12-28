import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from services.projects.msc_project_registry import ProjectRegistry
from services.projects.msc_project_namespace import read_component, annotate_component, NamespaceConflict


class ProjectNamespaceTests(unittest.TestCase):
    def test_identical_component_ids_do_not_cross(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = ProjectRegistry(Path(tmp)/"projects.db")
            for project in ("alpha","beta"):
                registry.register_project(project_id=project,title=project,project_kind="fixture")
                registry.bind_component(project,component_id="same",title=project+" title",
                    binding_kind="fixture",implementation=[],source_status="pending",owner_review_required=True)
            token_a,token_b="a"*40,"b"*40
            def grant(project,token,actions):
                return {"project":project,"principal":project+"-reviewer",
                        "token_sha256":hashlib.sha256(token.encode()).hexdigest(),"actions":actions}
            env={"MSC_PROJECT_NAMESPACE_GRANTS":json.dumps([
                grant("alpha",token_a,["read_component","annotate_component"]),
                grant("beta",token_b,["read_component"])])}
            a,b="Bearer "+token_a,"Bearer "+token_b
            self.assertEqual(read_component(registry,a,"alpha","same",environ=env)["component"]["title"],"alpha title")
            self.assertEqual(read_component(registry,b,"beta","same",environ=env)["component"]["title"],"beta title")
            for action in (lambda:read_component(registry,a,"beta","same",environ=env),
                           lambda:annotate_component(registry,a,"beta","same",{"expected_revision":0,"note":"forged"},environ=env),
                           lambda:annotate_component(registry,b,"beta","same",{"expected_revision":0,"note":"forged"},environ=env),
                           lambda:read_component(registry,a,"alpha","same",environ={})):
                with self.assertRaises(PermissionError): action()
            annotate_component(registry,a,"alpha","same",{"expected_revision":0,"note":"reviewed"},environ=env)
            with self.assertRaises(NamespaceConflict):
                annotate_component(registry,a,"alpha","same",{"expected_revision":0,"note":"stale"},environ=env)
            with self.assertRaises(ValueError):
                annotate_component(registry,a,"alpha","same",{"expected_revision":1,"note":"forged","project_id":"beta"},environ=env)
            alpha=read_component(registry,a,"alpha","same",environ=env)["component"]
            beta=read_component(registry,b,"beta","same",environ=env)["component"]
            self.assertEqual(alpha["note"],"reviewed")
            self.assertEqual(alpha["principal"],"alpha-reviewer")
            self.assertTrue(alpha["owner_review_required"])
            self.assertIsNone(beta["note"])
            self.assertEqual(beta["revision"],0)
            self.assertNotIn("token_sha256",json.dumps(alpha))
