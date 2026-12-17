import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.projects.msc_project_registry import ProjectRegistry
from services.projects.msc_project_namespace import annotate_component, read_lineage, read_component
from services.projects.msc_project_operation_lineage import RetryConflict


class ProjectLineageTests(unittest.TestCase):
    def test_retry_and_rollback_are_atomic_and_project_scoped(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = ProjectRegistry(Path(tmp)/"projects.db")
            grants=[]
            for project,token in (("alpha","a"*40),("beta","b"*40)):
                registry.register_project(project_id=project,title=project,project_kind="fixture")
                registry.bind_component(project,component_id="same",title="fixture",
                    binding_kind="fixture",implementation=[],source_status="pending",owner_review_required=True)
                grants.append({"project":project,"principal":"reviewer","token_sha256":hashlib.sha256(token.encode()).hexdigest(),
                               "actions":["read_component","annotate_component"]})
            env={"MSC_PROJECT_NAMESPACE_GRANTS":json.dumps(grants)}
            a,b="Bearer "+"a"*40,"Bearer "+"b"*40
            body={"expected_revision":0,"note":"first","request_key":"retry-key"}
            def write(header,project,payload):
                return annotate_component(registry,header,project,"same",payload,environ=env)
            first=write(a,"alpha",body)
            retry=write(a,"alpha",body)
            self.assertTrue(retry["replayed"])
            self.assertEqual(first["lineage"],retry["lineage"])
            with self.assertRaises(RetryConflict):
                write(a,"alpha",{**body,"note":"changed"})
            second=write(b,"beta",body)
            self.assertNotEqual(first["lineage"]["correlation_id"],second["lineage"]["correlation_id"])
            with sqlite3.connect(registry.db_path) as con:
                con.execute("""CREATE TRIGGER fail_lineage BEFORE INSERT ON project_annotation_lineage
                    BEGIN SELECT RAISE(ABORT,'fixture'); END""")
            with self.assertRaises(sqlite3.Error):
                write(a,"alpha",{"expected_revision":1,"note":"rollback","request_key":"failure"})
            self.assertEqual(read_component(registry,a,"alpha","same",environ=env)["component"]["revision"],1)
            page=read_lineage(registry,a,"alpha","same",environ=env)
            self.assertEqual(len(page["items"]),1)
            stages=page["items"][0]["stages"]
            self.assertEqual([s["parent_effect_id"] for s in stages],[None]+[s["effect_id"] for s in stages[:-1]])
            self.assertNotIn("request_digest",json.dumps(page))
            with self.assertRaises(PermissionError):
                read_lineage(registry,a,"beta","same",environ=env)
