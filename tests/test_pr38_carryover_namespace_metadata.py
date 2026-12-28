import hashlib
import json
import unittest
from services.projects.msc_project_namespace import authorize,scoped_http

class NamespaceMetadataTests(unittest.TestCase):
    def setUp(self):
        self.token="synthetic-fixture-token-"+"x"*40
        self.grant={"project":"fixture","principal":"reviewer",
                    "token_sha256":hashlib.sha256(self.token.encode()).hexdigest(),
                    "actions":["read_component"]}
    def test_duplicate_grant_keys_held(self):
        valid=json.dumps([self.grant])
        self.assertEqual(authorize("Bearer "+self.token,"fixture",environ={"MSC_PROJECT_NAMESPACE_GRANTS":valid}).project,"fixture")
        duplicate=valid.replace('"project": "fixture"','"project": "fixture", "project": "fixture"')
        with self.assertRaises(PermissionError):
            authorize("Bearer "+self.token,"fixture",environ={"MSC_PROJECT_NAMESPACE_GRANTS":duplicate})
    def test_invalid_route_metadata_never_reaches_handler_body(self):
        class Handler:
            class Headers:
                def get_all(self,*_):return ["fixture-a","fixture-b"]
            headers=Headers()
            close_connection=False
            def _body_json(self):raise AssertionError("body should not be read")
            def json(self,status,body):return status,body
        h=Handler()
        status,body=scoped_http(h,None,"/api/projects/scoped/fixture/components/item","POST")
        self.assertEqual(status,403)
        self.assertTrue(h.close_connection)
        status,_=scoped_http(h,None,"invalid-route","POST")
        self.assertEqual(status,404)
