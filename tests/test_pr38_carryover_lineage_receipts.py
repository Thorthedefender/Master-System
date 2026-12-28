import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from services.projects.msc_project_registry import ProjectRegistry
from services.projects.msc_project_namespace import annotate_component,read_component,read_lineage
from services.projects.msc_project_operation_lineage import RetryConflict

class LineageReceiptReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.registry=ProjectRegistry(Path(tmp.name)/"fixture.db")
        self.registry.register_project(project_id="fixture",title="Synthetic",project_kind="fixture")
        self.registry.bind_component("fixture",component_id="item",title="Synthetic",binding_kind="fixture",
                                     implementation=[],source_status="pending",owner_review_required=True)
        token="synthetic-fixture-token-"+"x"*40
        self.header="Bearer "+token
        self.env={"MSC_PROJECT_NAMESPACE_GRANTS":json.dumps([{"project":"fixture","principal":"reviewer",
                    "token_sha256":hashlib.sha256(token.encode()).hexdigest(),"actions":["read_component","annotate_component"]}])}
        self.body={"expected_revision":0,"note":"synthetic","request_key":"fixture-retry"}
        self.initial=self.write()
    def write(self):
        return annotate_component(self.registry,self.header,"fixture","item",self.body,environ=self.env)
    def page(self):
        return read_lineage(self.registry,self.header,"fixture","item",environ=self.env)
    def change_receipt(self,operation):
        with sqlite3.connect(self.registry.db_path) as c:
            raw=c.execute("SELECT receipt_json FROM project_annotation_lineage").fetchone()[0]
            val=json.loads(raw);operation(val)
            c.execute("UPDATE project_annotation_lineage SET receipt_json=?",(json.dumps(val),))
    def test_original_retry_and_page_preserve_lineage(self):
        self.assertTrue(self.write()["replayed"])
        self.assertEqual(self.page()["items"][0]["stages"],self.initial["lineage"]["stages"])
    def test_damaged_receipt_held_before_returning_payload_or_rewrite(self):
        self.change_receipt(lambda x:x["lineage"].update({"project_id":"foreign-fixture"}))
        for operation in (self.write,self.page):
            with self.assertRaisesRegex(RetryConflict,"integrity_held"):operation()
        self.assertEqual(read_component(self.registry,self.header,"fixture","item",environ=self.env)["component"]["revision"],1)
    def test_unexpected_metadata_not_returned(self):
        self.change_receipt(lambda x:x.update({"unexpected":"synthetic-hidden-marker"}))
        for operation in (self.write,self.page):
            with self.assertRaises(RetryConflict) as exc:operation()
            self.assertNotIn("synthetic-hidden-marker",str(exc.exception))
