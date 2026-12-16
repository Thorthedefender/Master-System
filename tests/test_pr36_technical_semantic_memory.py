"""Synthetic explicit technical semantic memory fixtures; no live corpus."""
import base64
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.identity.msc_identity_store import HumanIdentityStore
from services.fabric import msc_technical_semantic_memory as sem


class TechnicalSemanticTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=HumanIdentityStore(Path(temp.name)/"semantic-fixture.sqlite3")
        self.token="synthetic-semantic-token-"+"x"*32
        self.grant={"token_sha256":hashlib.sha256(self.token.encode()).hexdigest(),
            "project":"fixture-project","principal":"fixture-principal",
            "actions":["stage","view","review","remove","index"],"sources":[]}
        self.raw={}
        self.scope=None

    def source(self,ident,raw,revision="v1",fmt="jsonl",source_class="technical_manifest",retain_until="9999-01-01",**options):
        key=(ident,revision)
        self.raw[key]=raw
        self.grant["sources"].append({"source_id":ident,"source_revision":revision,
            "sha256":hashlib.sha256(raw).hexdigest(),"format":fmt,"source_class":source_class,
            "permission_ref":"explicit-fixture-source","retain_until":retain_until,
            "subjects":[{"id":"service-a","kind":"service"},{"id":"service-b","kind":"service"}],**options})
        self.scope=self.authorize()
        return key

    def authorize(self,grant=None,project="fixture-project"):
        with patch.dict(os.environ,{"MSC_TECHNICAL_SEMANTIC_GRANTS":json.dumps([grant or self.grant])}):
            return sem.authorize("Bearer "+self.token,project)

    def key(self,key):
        return {"source_id":key[0],"source_revision":key[1]}

    def stage(self,key,scope=None,raw=None):
        return sem.stage(self.store,scope or self.scope,{**self.key(key),
            "content_base64":base64.b64encode(self.raw[key] if raw is None else raw).decode(),"confirm":True})

    def inventory(self,**kwargs):
        return sem.inventory(self.store,self.scope,**kwargs)

    def approve(self,row,action="accept",scope=None):
        scope=scope or self.scope
        body={"source_id":row["source_id"],"source_revision":row["source_revision"],
            "candidate_id":row["candidate_id"],"action":action}
        p=sem.preview(self.store,scope,body)
        return sem.review(self.store,scope,{**body,"revision":p["revision"],"preview_token":p["preview_token"],"confirm":True})

    def fact(self,prop="version",value="1.2",subject="service-a"):
        return json.dumps({"subject":subject,"property":prop,"value":value},separators=(",",":")).encode()

    def test_source_supported_spans_and_deterministic_overlap(self):
        raw=b"\r\n".join(self.fact("component_count",i,"service-a") for i in range(30))+b"\r\n"
        key=self.source("manifest",raw)
        grant=self.scope.sources[key]
        a,chunks=sem.extract(raw,grant)
        b,again=sem.extract(raw,grant)
        self.assertEqual(a,b)
        self.assertEqual(chunks,again)
        self.assertGreater(len(chunks),1)
        self.assertLess(chunks[1]["start"],chunks[0]["end"])
        self.assertEqual(len(a),30)
        self.assertEqual(len({(r["start"],r["end"]) for r in a}),30)
        for row in a:
            self.assertEqual(hashlib.sha256(raw[row["start"]:row["end"]]).hexdigest(),row["span_sha256"])
        result=self.stage(key)
        self.assertEqual(result["source_units"],30)
        self.assertTrue(self.stage(key)["replay"])
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT raw FROM technical_semantic_source").fetchone()[0],raw)
        self.assertEqual(self.inventory()["supported_extracted_units"],30)

    def test_json_csv_and_exact_quote_transformations(self):
        a=self.source("json",self.fact())
        b=self.source("csv",b"subject,property,value\r\nservice-a,version,1.2\r\n",fmt="csv")
        c=self.source("quoted",b"service-a\tversion\t1.2\n",fmt="fact_lines")
        for key in (a,b,c):
            self.stage(key)
        rows=self.inventory()["items"]
        self.assertEqual({r["transformation"] for r in rows},{"structured_projection","exact_structured_quote"})
        self.assertEqual(len({r["content_id"] for r in rows}),1)
        self.assertEqual(len({r["candidate_id"] for r in rows}),3)
        for row in rows:
            self.approve(row)
        result=self.inventory()
        self.assertEqual(result["eligible_source_units"],3)
        self.assertEqual(result["accepted_eligible_units"],3)
        self.assertEqual(result["accepted_unique_records"],1)
        self.assertEqual(result["unique_yield"],1/3)
        page=sem.accepted_page(self.store,self.scope)
        self.assertEqual(page["visible_unique_records"],result["retrievable_unique_records"])
        self.assertEqual(len(page["items"][0]["provenance"]),3)
        self.assertEqual(result["automatic_accepted"],0)
        self.assertEqual(result["automatic_yield"],0)

    def test_empty_unsupported_protected_and_ungranted_content_holds(self):
        sources=[
            (self.source("empty",b"\n"),"empty_or_nonextractable"),
            (self.source("unsupported",b"unparsed",fmt="pdf"),"parser_unsupported"),
            (self.source("protected",b"protected source",source_class="protected_review"),"protected_review_required"),
            (self.source("unknown-subject",self.fact(subject="unknown")),"unsupported_or_ungranted_fact"),
            (self.source("unknown-property",self.fact("personal_trait","unknown")),"unsupported_or_ungranted_fact"),
            (self.source("bad-json",b'{"subject":"service-a","subject":"service-b"}'),"duplicate_json_key")]
        for key,reason in sources:
            self.assertEqual(self.stage(key)["reason"],reason)
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM technical_semantic_source WHERE raw IS NOT NULL").fetchone()[0],0)
        result=self.inventory()
        self.assertEqual(result["accepted_unique_records"],0)
        self.assertIsNone(result["unique_yield"])
        self.assertEqual(sum(result["source_states"].values()),len(sources))

    def test_resource_limits_and_timeout_abstention(self):
        key=self.source("lines",self.fact()+b"\n")
        grant=self.scope.sources[key]
        for raw,reason in ((b"x"*(sem.MAX_BYTES+1),"source_size_limit"),
            (b"\n"*(sem.MAX_LINES+1),"source_line_limit"),
            (b"x"*(sem.MAX_LINE+1),"source_line_size_limit")):
            with self.assertRaisesRegex(sem.Abstain,reason):
                sem.extract(raw,grant)
        times=iter([0,sem.TIME_BUDGET+1])
        with self.assertRaisesRegex(sem.Abstain,"extraction_time_budget"):
            sem.extract(self.raw[key],grant,clock=lambda:next(times))
        self.assertEqual(self.stage(key)["disposition"],"staged")

    def test_exact_source_hash_and_scope_permissions(self):
        key=self.source("manifest",self.fact())
        with self.assertRaises(PermissionError):
            self.stage(key,raw=self.fact(value="2.0"))
        denied={**self.grant,"actions":["view"]}
        with self.assertRaises(PermissionError):
            self.stage(key,scope=self.authorize(denied))
        self.stage(key)
        row=self.inventory()["items"][0]
        with self.assertRaises(PermissionError):
            self.approve(row,scope=self.authorize(denied))
        narrow={**self.grant,"sources":[]}
        self.assertEqual(sem.inventory(self.store,self.authorize(narrow))["items"],[])
        other={**self.grant,"project":"other-project"}
        self.assertEqual(sem.inventory(self.store,self.authorize(other,"other-project"))["items"],[])

    def test_corrupted_candidate_cannot_be_approved(self):
        key=self.source("manifest",self.fact())
        self.stage(key)
        row=self.inventory()["items"][0]
        with self.store.connect() as c:
            c.execute("UPDATE technical_semantic_candidate SET value_json=?",('"9.9"',))
        with self.assertRaises(PermissionError):
            self.approve(row)
        self.assertEqual(self.inventory()["accepted_unique_records"],0)
        self.assertEqual(self.inventory()["candidate_integrity_holds"],1)

    def test_conflicting_explicit_facts_held_and_decline_resolves(self):
        a=self.source("first",self.fact())
        b=self.source("second",self.fact(value="2.0"))
        self.stage(a)
        self.stage(b)
        rows=self.inventory()["items"]
        self.assertTrue(all(r["conflict_hold"] for r in rows))
        with self.assertRaisesRegex(ValueError,"semantic_conflict_requires_resolution"):
            self.approve(rows[0])
        self.approve(rows[1],"decline")
        self.approve(rows[0])
        result=self.inventory()
        self.assertEqual(result["accepted_unique_records"],1)
        self.assertEqual(result["candidate_states"]["declined"],1)
        self.assertEqual(result["automatic_accepted"],0)

    def test_explicit_correction_and_removal_cascade(self):
        a=self.source("manifest",self.fact())
        self.stage(a)
        self.approve(self.inventory()["items"][0])
        b=self.source("manifest",self.fact(value="2.0"),revision="v2",supersedes_revision="v1")
        self.stage(b)
        self.assertEqual(self.inventory()["accepted_unique_records"],0)
        row=self.inventory()["items"][0]
        self.assertEqual(row["source_revision"],"v2")
        self.approve(row)
        self.assertEqual(self.inventory()["accepted_unique_records"],1)
        removed=sem.remove(self.store,self.scope,{**self.key(b),"confirm":True})
        self.assertEqual(removed["removed_candidate_rows"],1)
        self.assertEqual(self.inventory()["accepted_unique_records"],0)
        self.assertEqual(sem.accepted_page(self.store,self.scope)["items"],[])
        with self.store.connect() as c:
            self.assertIsNone(c.execute("SELECT raw FROM technical_semantic_source WHERE source_revision='v2'").fetchone()[0])
            self.assertEqual(c.execute("SELECT disposition FROM technical_semantic_source WHERE source_revision='v1'").fetchone()[0],"superseded")
        self.assertEqual(self.stage(b)["disposition"],"deleted")

    def test_retention_gates_and_explicit_sweep(self):
        key=self.source("dated",self.fact(),retain_until="2030-01-01")
        with patch.object(sem,"stamp",return_value="2029-12-31T00:00:00.000000+00:00"):
            self.stage(key)
            self.approve(self.inventory()["items"][0])
        with patch.object(sem,"stamp",return_value="2030-01-01T00:00:00.000000+00:00"):
            self.assertEqual(self.inventory()["accepted_unique_records"],0)
            self.assertEqual(self.inventory()["source_states"]["expired"],1)
            result=sem.expire(self.store,self.scope,{"confirm":True,"limit":1})
            self.assertEqual(result["expired_sources"],1)
        with self.store.connect() as c:
            self.assertIsNone(c.execute("SELECT raw FROM technical_semantic_source").fetchone()[0])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM technical_semantic_candidate").fetchone()[0],0)

    def test_review_preview_duplicate_and_explicit_outcome(self):
        a=self.source("first",self.fact())
        b=self.source("second",self.fact())
        self.stage(a)
        self.stage(b)
        row=self.inventory()["items"][0]
        body={"source_id":row["source_id"],"source_revision":row["source_revision"],
            "candidate_id":row["candidate_id"],"action":"accept"}
        p=sem.preview(self.store,self.scope,body)
        self.assertEqual(p["exact_duplicate_count"],1)
        self.assertFalse(p["automatic_merge"])
        self.assertIsNone(p["truth_confidence"])
        self.approve(row)
        self.assertTrue(sem.review(self.store,self.scope,{**body,"revision":1,"preview_token":p["preview_token"],"confirm":True})["idempotent_replay"])
        result=self.inventory()
        self.assertEqual(result["accepted_unique_records"],1)
        self.assertEqual(result["automatic_accepted"],0)

    def test_restart_and_stale_source_revision(self):
        a=self.source("manifest",self.fact())
        self.stage(a)
        self.approve(self.inventory()["items"][0])
        b=self.source("manifest",self.fact(value="2.0"),revision="v2")
        with self.assertRaisesRegex(ValueError,"semantic_explicit_supersession_required"):
            self.stage(b)
        for _ in range(2):
            self.store=HumanIdentityStore(self.store.db_path)
            self.assertEqual(self.inventory()["accepted_unique_records"],1)
            with self.store.connect() as c:
                self.assertEqual(c.execute("PRAGMA quick_check").fetchone()[0],"ok")

    def test_index_preview_swap_and_stale_scope(self):
        key=self.source("manifest",self.fact())
        self.stage(key)
        self.approve(self.inventory()["items"][0])
        p=sem.index_preview(self.store,self.scope)
        self.assertEqual(p["unique_count"],1)
        sem.index_commit(self.store,self.scope,{"preview_token":p["preview_token"],"confirm":True})
        found=sem.search(self.store,self.scope,"service-a","version")
        self.assertTrue(found["index_current"])
        self.assertEqual(found["items"][0]["value"],"1.2")
        narrow=self.authorize({**self.grant,"sources":[]})
        self.assertEqual(sem.search(self.store,narrow,"service-a","version")["items"],[])
        sem.remove(self.store,self.scope,{**self.key(key),"confirm":True})
        self.assertEqual(sem.search(self.store,self.scope,"service-a","version")["items"],[])
        with self.assertRaises(ValueError):
            sem.index_commit(self.store,self.scope,{"preview_token":p["preview_token"],"confirm":True})

    def test_index_and_review_atomic_faults(self):
        import sqlite3
        key=self.source("manifest",self.fact())
        self.stage(key)
        row=self.inventory()["items"][0]
        with self.store.connect() as c:
            c.execute("""CREATE TRIGGER semantic_receipt_fault BEFORE INSERT ON technical_semantic_receipt
                BEGIN SELECT RAISE(ABORT,'fixture fault'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.approve(row)
        self.assertEqual(self.inventory()["items"][0]["status"],"pending")
        with self.store.connect() as c:
            c.execute("DROP TRIGGER semantic_receipt_fault")
        self.approve(row)
        p=sem.index_preview(self.store,self.scope)
        body={"preview_token":p["preview_token"],"confirm":True}
        sem.index_commit(self.store,self.scope,body)
        with self.store.connect() as c:
            c.execute("""CREATE TRIGGER semantic_index_fault BEFORE INSERT ON technical_semantic_index_entry
                BEGIN SELECT RAISE(ABORT,'fixture fault'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            sem.index_commit(self.store,self.scope,body)
        self.assertTrue(sem.search(self.store,self.scope,"service-a","version")["index_current"])

    def test_batch_reprocess_and_diagnostics(self):
        a=self.source("manifest",self.fact())
        b=self.source("protected",b"held",source_class="protected_review")
        items=[{**self.key(k),"content_base64":base64.b64encode(self.raw[k]).decode()} for k in (a,b)]
        self.assertEqual(sem.reprocess_preview(self.store,self.scope,items[0])["new_unique"],1)
        result=sem.batch_stage(self.store,self.scope,{"items":items,"confirm":True})
        self.assertEqual(len(result["items"]),2)
        self.assertEqual(sem.reprocess_preview(self.store,self.scope,items[0])["duplicate_unique"],1)
        self.assertEqual(sem.diagnostics(self.store,self.scope)["external_embedding"],"disabled")
        self.assertEqual(self.inventory()["accepted_unique_records"],0)


if __name__=="__main__":
    unittest.main()
