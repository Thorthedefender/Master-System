"""Synthetic non-person explicit technical declarations; no corpus analysis."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_technical_relationships import (authorize_technical,declare,ontology,retire,structured_reference,
    graph_page,graph_walk,graph_metrics,integrity_scan,orphan_preview,
    correction_preview,correction_commit,audit_export,legacy_page,ONTOLOGY,install)
from services.identity.msc_identity_enrollment import digest,stamp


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
            "project":"fixture-project","principal":"fixture-principal","actions":["declare","view_ontology","view_graph","withdraw","delete"],
            "endpoints":[{"endpoint_id":i,"kind":k} for i,k in
                [("service-a","service"),("service-b","service"),("file-a","file"),("file-b","file"),("doc-a","document"),("doc-b","document"),("project-a","project"),
                 ("artifact-a","artifact"),("artifact-b","artifact"),("package-a","package"),("package-b","package")]],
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


    def grant_more(self,*declarations):
        self.grant["declarations"].extend({**d,"permission_ref":"explicit-fixture-authorization"} for d in declarations)
        with patch.dict(os.environ,{"MSC_TECHNICAL_RELATIONSHIP_GRANTS":json.dumps([self.grant])}):
            self.scope=authorize_technical("Bearer "+TOKEN,"fixture-project")

    def page(self):
        return graph_page(self.store,self.scope)["items"]

    def test_conflict_negation_and_unknown_candidate(self):
        negative={**declaration("neg"),"polarity":"negative"}
        unknown={**declaration("unknown-kind","custom-predicate"),"hold":"unsupported_predicate"}
        ambiguous={**declaration("ambiguous"),"hold":"ambiguous_endpoint"}
        self.grant_more(negative,unknown,ambiguous)
        self.add(declaration("one"))
        self.assertEqual(self.add(negative)["status"],"held")
        self.assertEqual(self.add(unknown)["status"],"held")
        self.assertEqual(self.add(ambiguous)["status"],"held")
        self.assertEqual(self.counts(),(1,1))
        self.assertEqual(self.page(),[])
        self.assertEqual(graph_metrics(self.store,self.scope)["unresolved_assertions"],3)
        # A narrower grant must not bypass the negative assertion.
        narrow={**self.grant,"declarations":[self.grant["declarations"][0]]}
        with patch.dict(os.environ,{"MSC_TECHNICAL_RELATIONSHIP_GRANTS":json.dumps([narrow])}):
            scope=authorize_technical("Bearer "+TOKEN,"fixture-project")
            self.assertEqual(graph_page(self.store,scope)["items"],[])

    def test_negative_first_has_no_positive_edge(self):
        neg={**declaration("neg"),"polarity":"negative"}
        self.grant_more(neg)
        self.assertEqual(self.add(neg)["status"],"negative")
        self.assertEqual(self.add(declaration("one"))["status"],"held")
        self.assertEqual(self.counts(),(0,0))

    def test_dates_supersession_and_retirement(self):
        future={**declaration("future"),"valid_from":"9999-01-01","valid_to":"9999-12-31"}
        expired={**declaration("expired"),"retain_until":"2000-01-01"}
        revised={**declaration("one","depends_on","service-b","service-a"),"source_revision":"v2","supersedes_revision":"v1"}
        self.grant_more(future,expired,revised)
        first=self.add(declaration("one"))
        self.add(future)
        self.assertEqual(self.add(expired)["status"],"rejected")
        self.assertEqual(len(self.page()),1)
        new=self.add(revised)
        self.assertNotEqual(first["edge_id"],new["edge_id"])
        self.assertEqual([x["edge_id"] for x in self.page()],[new["edge_id"]])
        key={k:revised[k] for k in ("source_id","occurrence_id","source_revision")}
        self.assertEqual(retire(self.store,self.scope,{**key,"action":"withdraw","confirm":True})["status"],"withdrawn")
        self.assertEqual(self.page(),[])
        self.assertTrue(self.add(revised)["idempotent_replay"])
        self.assertEqual(self.add(revised)["status"],"withdrawn")
        with self.assertRaises(ValueError):
            self.add({**declaration("one"),"valid_from":"2027-02-30"})
        with self.assertRaises(ValueError):
            self.add({**declaration("one"),"valid_from":"2027-01-02","valid_to":"2027-01-01"})

    def test_structured_reference_types(self):
        items=[
            ("doc","document_citation","references","doc-a","doc-b"),
            ("member","project_member","contains","project-a","file-a"),
            ("build","build_input","derived_from","artifact-a","file-a"),
            ("package","package_dependency","depends_on","package-a","package-b"),
            ("file","file_dependency","depends_on","file-a","file-b"),
            ("service","service_dependency","depends_on","service-a","service-b"),
            ("attachment","evidence_attachment","attached_to","doc-a","artifact-b")]
        self.grant_more(*(declaration(o,p,l,r) for o,k,p,l,r in items))
        for o,k,p,l,r in items:
            body=declaration(o,p,l,r)
            body.pop("predicate")
            result=structured_reference(self.store,self.scope,{**body,"schema":"MSC-TECHNICAL-REFERENCE-1.0","kind":k,"confirm":True})
            self.assertEqual(result["status"],"active")
        self.assertEqual(self.counts(),(7,7))
        self.assertEqual(len(self.page()),7)
        with self.assertRaises(PermissionError):
            structured_reference(self.store,self.scope,{"schema":"MSC-TECHNICAL-REFERENCE-1.0","kind":"document_citation",
                "source_id":"fixture-manifest","occurrence_id":"doc","source_revision":"v1",
                "from_id":"service-a","to_id":"service-b","confirm":True})

    def test_pagination_cycle_provenance_and_scope(self):
        self.add(declaration("one"))
        self.add(declaration("two"))
        self.add(declaration("reverse","depends_on","service-b","service-a"))
        p1=graph_page(self.store,self.scope,limit=1)
        p2=graph_page(self.store,self.scope,after=p1["next"],limit=1)
        self.assertIsNone(p2["next"])
        self.assertNotEqual(p1["items"][0]["edge_id"],p2["items"][0]["edge_id"])
        self.assertEqual(sum(len(e["provenance"]) for e in self.page()),3)
        self.assertTrue(any(e["cycle"] for e in graph_walk(self.store,self.scope,"service-a")["items"]))
        self.assertTrue(graph_walk(self.store,self.scope,"service-a",limit=1)["truncated"])
        with self.assertRaises(PermissionError):
            graph_walk(self.store,self.scope,"not-authorized")
        with self.assertRaises(ValueError):
            graph_page(self.store,self.scope,limit=101)

    def test_integrity_and_explicit_orphan_preview(self):
        replacement={**declaration("one","depends_on","service-b","service-a"),"source_revision":"v2","supersedes_revision":"v1"}
        self.grant_more(replacement)
        self.add(declaration("one"))
        with self.store.connect() as c:
            c.execute("DELETE FROM technical_relationship_occurrence")
        self.assertEqual(self.page(),[])
        self.assertEqual(integrity_scan(self.store,self.scope)["findings"],{"missing_occurrence":1})
        result=orphan_preview(self.store,self.scope,{"source_id":"fixture-manifest","occurrence_id":"one","source_revision":"v1","replacement_revision":"v2"})
        self.assertTrue(result["read_only"])
        self.assertEqual(result["replacement"]["to_id"],"service-a")
        self.assertEqual(self.counts(),(1,0))
        with self.assertRaises(PermissionError):
            orphan_preview(self.store,self.scope,{"source_id":"fixture-manifest","occurrence_id":"one","source_revision":"v1","replacement_revision":"v3"})

    def test_concurrent_declaration_and_event_dedup(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:self.add(declaration("one")),range(8)))
        self.assertEqual(sum(x["edge_created"] for x in results),1)
        self.assertEqual(sum(x["occurrence_created"] for x in results),1)
        self.assertEqual(self.counts(),(1,1))
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM technical_relationship_event").fetchone()[0],1)

    def test_atomic_rollback_and_delete_gate(self):
        with self.store.connect() as c:
            c.execute("""CREATE TRIGGER fixture_failure BEFORE INSERT ON technical_relationship_event
                BEGIN SELECT RAISE(ABORT,'synthetic failure'); END""")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            self.add(declaration("one"))
        self.assertEqual(self.counts(),(0,0))
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM technical_relationship_assertion").fetchone()[0],0)
            c.execute("DROP TRIGGER fixture_failure")
        self.add(declaration("one"))
        key={k:declaration("one")[k] for k in ("source_id","occurrence_id","source_revision")}
        restricted={**self.grant,"actions":["declare","view_graph"]}
        with patch.dict(os.environ,{"MSC_TECHNICAL_RELATIONSHIP_GRANTS":json.dumps([restricted])}):
            scope=authorize_technical("Bearer "+TOKEN,"fixture-project")
            with self.assertRaises(PermissionError):
                retire(self.store,scope,{**key,"action":"delete","confirm":True})
        self.assertEqual(len(self.page()),1)
        self.assertEqual(retire(self.store,self.scope,{**key,"action":"delete","confirm":True})["status"],"deleted")
        self.assertEqual(self.page(),[])
        self.assertEqual(self.counts(),(1,1))


    def test_correction_preview_and_commit_preserve_old_assertion(self):
        revision={**declaration("one","depends_on","service-b","service-a"),
            "source_revision":"v2","supersedes_revision":"v1"}
        self.grant_more(revision)
        first=self.add(declaration("one"))
        preview=correction_preview(self.store,self.scope,{"source_id":"fixture-manifest",
            "occurrence_id":"one","source_revision":"v1","replacement_revision":"v2"})
        self.assertEqual(preview["prior_assertion_id"],first["assertion_id"])
        result=correction_commit(self.store,self.scope,{"declaration":preview["replacement"],
            "preview_token":preview["preview_token"],"confirm":True})
        self.assertEqual(result["status"],"active")
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT status FROM technical_relationship_assertion WHERE assertion_id=?",
                (first["assertion_id"],)).fetchone()[0],"superseded")
        self.assertEqual(len(self.page()),1)

    def test_legacy_additive_restart_and_unknown_ontology_held(self):
        key=("fixture-manifest","one","v1")
        pair,permission,_=self.scope.declarations[key]
        eid="tech-"+digest([self.scope.project,self.scope.principal,ONTOLOGY,*pair])
        with self.store.connect() as c:
            c.execute("DROP TABLE technical_memory_outbox")
            c.execute("DROP TABLE technical_memory_decision_receipt")
            c.execute("DROP TABLE technical_memory_hold")
            c.execute("DROP TABLE technical_memory_event")
            c.execute("DROP TABLE technical_memory_source")
            c.execute("DROP TABLE technical_memory_item")
            c.execute("DROP TABLE technical_relationship_event")
            c.execute("DROP TABLE technical_relationship_assertion")
            c.execute("INSERT INTO technical_relationship_edge VALUES(?,?,?,?,?,?,?,?,?,?)",
                (eid,self.scope.project,self.scope.principal,ONTOLOGY,*pair,stamp()))
            c.execute("INSERT INTO technical_relationship_occurrence VALUES(?,?,?,?,?,?,?,?,?)",
                (self.scope.project,self.scope.principal,*key,eid,permission,
                 digest([ONTOLOGY,*key,*pair,permission]),stamp()))
        for _ in range(2):
            self.store=HumanIdentityStore(self.store.db_path)
            held=legacy_page(self.store,self.scope)["items"]
            self.assertEqual(len(held),1)
            self.assertEqual(held[0]["reason"],"legacy_receipt_requires_review")
            self.assertFalse(held[0]["verified_active"])
            self.assertEqual(self.page(),[])
            self.assertEqual(self.counts(),(1,1))
        self.assertEqual(self.add(declaration("one"))["status"],"held")
        with self.store.connect() as c:
            c.execute("UPDATE technical_relationship_edge SET ontology='legacy-unknown'")
        self.assertEqual(legacy_page(self.store,self.scope)["items"][0]["reason"],
            "unknown_legacy_ontology_or_missing_edge")
        export=audit_export(self.store,self.scope)
        self.assertEqual(export["legacy_held"],{"unknown_legacy_ontology_or_missing_edge":1})
        self.assertNotIn("service-a",json.dumps(export))

    def test_http_reference_to_graph_to_receipt(self):
        from io import BytesIO
        from services.identity.msc_identity_enrollment_api import post,get,PREFIX
        class Handler:
            def __init__(self,body=None):
                raw=json.dumps(body).encode() if body is not None else b""
                self.headers={"Authorization":"Bearer "+TOKEN,"Content-Type":"application/json",
                    "Content-Length":str(len(raw))}
                self.rfile=BytesIO(raw)
                self.close_connection=False
            def json(self,status,payload):
                return status,payload
        d=declaration("one")
        d.pop("predicate")
        body={**d,"schema":"MSC-TECHNICAL-REFERENCE-1.0","kind":"service_dependency",
            "project":"fixture-project","confirm":True}
        code,payload=post(Handler(body),self.store,PREFIX+"technical/reference")
        self.assertEqual(code,200)
        eid=payload["result"]["edge_id"]
        code,payload=get(Handler(),self.store,PREFIX+"technical/page","project=fixture-project")
        self.assertEqual(code,200)
        self.assertEqual(payload["result"]["items"][0]["edge_id"],eid)
        self.assertEqual(payload["result"]["items"][0]["provenance"][0]["source_revision"],"v1")
        for invalid in ({**body,"inferred_trait":"no"},{**body,"project":"other-project"},
                        {**body,"to_id":"unregistered-service"}):
            code,_=post(Handler(invalid),self.store,PREFIX+"technical/reference")
            self.assertIn(code,(403,409))
        self.assertEqual(self.counts(),(1,1))


if __name__=="__main__":
    unittest.main()
