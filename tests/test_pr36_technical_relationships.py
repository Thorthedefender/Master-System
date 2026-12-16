"""Synthetic non-person explicit technical declarations; no corpus analysis."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_technical_relationships import authorize_technical,declare,ontology


TOKEN="technical-fixture-token-"+"x"*32


def declaration(occ,predicate="depends_on",left="service-a",right="service-b"):
    return {"source_id":"fixture-manifest","occurrence_id":occ,"source_revision":"v1",
        "predicate":predicate,"from_id":left,"to_id":right}


class TechnicalRelationshipTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=HumanIdentityStore(Path(temp.name)/"fixture.sqlite3")
        self.grant={"token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),
            "project":"fixture-project","principal":"fixture-principal","actions":["declare","view_ontology"],
            "endpoints":[{"endpoint_id":i,"kind":k} for i,k in
                [("service-a","service"),("service-b","service"),("file-a","file"),("file-b","file")]],
            "declarations":[{**d,"permission_ref":"explicit-fixture-authorization"} for d in
                [declaration("one"),declaration("two"),declaration("reverse","depends_on","service-b","service-a"),
                 declaration("sym","equivalent_version","file-a","file-b")]]}
        env=patch.dict(os.environ,{"MSC_TECHNICAL_RELATIONSHIP_GRANTS":json.dumps([self.grant])})
        env.start()
        self.addCleanup(env.stop)
        self.scope=authorize_technical("Bearer "+TOKEN,"fixture-project")

    def add(self,body):
        return declare(self.store,self.scope,{**body,"confirm":True})

    def counts(self):
        with self.store.connect() as c:
            return tuple(c.execute("SELECT COUNT(*) FROM "+table).fetchone()[0] for table in
                         ("technical_relationship_edge","technical_relationship_occurrence"))

    def test_deterministic_identity_and_occurrence_multiplicity(self):
        first=self.add(declaration("one"))
        replay=self.add(declaration("one"))
        second=self.add(declaration("two"))
        self.assertEqual(first["edge_id"],second["edge_id"])
        self.assertTrue(replay["idempotent_replay"])
        self.assertFalse(second["edge_created"])
        self.assertTrue(second["occurrence_created"])
        self.assertEqual(self.counts(),(1,2))

    def test_direction_and_symmetric_canonicalization(self):
        first=self.add(declaration("one"))
        reverse=self.add(declaration("reverse","depends_on","service-b","service-a"))
        self.assertNotEqual(first["edge_id"],reverse["edge_id"])
        a=self.add(declaration("sym","equivalent_version","file-a","file-b"))
        b=self.add(declaration("sym","equivalent_version","file-b","file-a"))
        self.assertEqual(a["edge_id"],b["edge_id"])
        self.assertTrue(b["idempotent_replay"])

    def test_strict_scope_and_type_validation(self):
        for body,error in [
            (declaration("unknown"),PermissionError),
            (declaration("one","depends_on","service-a","file-a"),ValueError),
            (declaration("one","depends_on","service-a","unknown"),PermissionError),
            (declaration("one","unsupported"),ValueError),
            ({**declaration("one"),"inference":"not allowed"},ValueError)]:
            with self.subTest(body=body),self.assertRaises(error):
                self.add(body)
        with self.assertRaises(PermissionError):
            authorize_technical("Bearer "+TOKEN,"other-project")
        with self.assertRaises(PermissionError):
            authorize_technical("Bearer "+"z"*40,"fixture-project")
        self.assertEqual(self.counts(),(0,0))

    def test_person_endpoint_configuration_rejected(self):
        altered={**self.grant,"endpoints":[*self.grant["endpoints"],{"endpoint_id":"not-technical","kind":"person"}]}
        with patch.dict(os.environ,{"MSC_TECHNICAL_RELATIONSHIP_GRANTS":json.dumps([altered])}):
            with self.assertRaises(PermissionError):
                authorize_technical("Bearer "+TOKEN,"fixture-project")
        self.assertFalse(ontology(self.scope)["inference_permitted"])
        self.assertFalse(ontology(self.scope)["person_endpoints_permitted"])


if __name__=="__main__":
    unittest.main()
