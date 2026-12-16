"""Synthetic scoped relational memory fixtures; never reads a live corpus."""
from concurrent.futures import ThreadPoolExecutor
import sqlite3
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_technical_relationships import authorize_technical, declare, retire, graph_page
from services.relational.msc_technical_relational_memory import (intake, decide, lookup, candidate_status, preview,
    notifications, acknowledge, reconciliation, candidates, history)


class TechnicalMemoryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=HumanIdentityStore(Path(temp.name)/"memory-fixture.sqlite3")
        self.token="technical-memory-fixture-"+"x"*32
        self.grant={"token_sha256":hashlib.sha256(self.token.encode()).hexdigest(),
            "project":"project-fixture","principal":"principal-fixture",
            "actions":["declare","view_graph","withdraw","memory_intake","memory_review","memory_view","memory_remove","memory_dispatch"],
            "endpoints":[{"endpoint_id":x,"kind":"service"} for x in ("service-a","service-b","service-c")],
            "declarations":[],"memory_grants":[]}
        self.add_grant("first")
        self.add_grant("second")
        self.add_grant("corrected",revision="v2",left="service-a",right="service-c",supersedes_revision="v1")
        # Correction uses a replacement revision of the first occurrence.
        self.grant["declarations"][-1]["occurrence_id"]="first"
        self.grant["memory_grants"][-1]["occurrence_id"]="first"
        self.scope=self.authorize()

    def add_grant(self,occ,revision="v1",left="service-a",right="service-b",destination="memory-owner",**options):
        key={"source_id":"manifest","occurrence_id":occ,"source_revision":revision}
        self.grant["declarations"].append({**key,"predicate":"depends_on","from_id":left,"to_id":right,
            "permission_ref":"fixture-source",**options})
        self.grant["memory_grants"].append({**key,"destination":destination,"permission_ref":"fixture-memory"})

    def authorize(self,grant=None,project="project-fixture"):
        with patch.dict(os.environ,{"MSC_TECHNICAL_RELATIONSHIP_GRANTS":json.dumps([grant or self.grant])}):
            return authorize_technical("Bearer "+self.token,project)

    def key(self,occ="first",revision="v1"):
        return {"source_id":"manifest","occurrence_id":occ,"source_revision":revision,"destination":"memory-owner"}

    def declare(self,occ="first",revision="v1"):
        row=next(d for d in self.grant["declarations"] if d["occurrence_id"]==occ and d["source_revision"]==revision)
        return declare(self.store,self.scope,{**{k:v for k,v in row.items() if k!="permission_ref"},"confirm":True})

    def submit(self,occ="first",revision="v1",right="service-b",scope=None,**override):
        return intake(self.store,scope or self.scope,{**self.key(occ,revision),"predicate":"depends_on",
            "from_id":"service-a","to_id":right,"confirm":True,**override})

    def decision(self,occ="first",revision="v1",action="accept",version=1,scope=None):
        active=scope or self.scope
        key=self.key(occ,revision)
        p=preview(self.store,active,{**key,"action":action})
        return decide(self.store,active,{**key,"action":action,"revision":version,
            "preview_token":p["preview_token"],"operation_key":f"op-{action}-{version}","confirm":True})

    def visible(self,**options):
        return lookup(self.store,self.scope,"memory-owner",**options)["items"]

    def test_explicit_intake_and_scope(self):
        with self.assertRaises(PermissionError):
            self.submit()
        self.declare()
        for changed in ({"destination":"different-owner"},{"to_id":"service-c"},{"private_trait":"x"}):
            with self.assertRaises((PermissionError,ValueError)):
                self.submit(**changed)
        narrow={**self.grant,"memory_grants":[]}
        with self.assertRaises(PermissionError):
            self.submit(scope=self.authorize(narrow))
        pending=self.submit()
        self.assertEqual(pending["status"],"pending")
        self.assertEqual(self.visible(),[])
        self.assertFalse(self.submit()["created"])
        self.assertEqual(self.decision()["status"],"accepted")
        self.assertEqual(len(self.visible()),1)

    def test_duplicate_occurrences_share_item_and_keep_provenance(self):
        self.declare()
        self.declare("second")
        first=self.submit()
        second=self.submit("second")
        self.assertEqual(first["memory_id"],second["memory_id"])
        self.assertNotEqual(first["candidate_id"],second["candidate_id"])
        self.decision()
        self.decision("second")
        self.assertEqual(len(self.visible()),1)
        self.assertEqual(len(self.visible()[0]["provenance"]),2)
        self.assertEqual(len(graph_page(self.store,self.scope)["items"]),1)

    def test_decision_scope_revision_and_decline(self):
        self.declare()
        self.submit()
        restricted={**self.grant,"actions":["memory_view"]}
        with self.assertRaises(PermissionError):
            self.decision(scope=self.authorize(restricted))
        with self.assertRaises(ValueError):
            self.decision(version=2)
        self.assertEqual(self.decision(action="decline")["status"],"declined")
        self.assertEqual(self.visible(),[])
        with self.assertRaises(ValueError):
            self.decision(version=2)

    def test_withdrawal_correction_and_minimization(self):
        self.declare()
        self.submit()
        self.decision()
        self.declare("first","v2")
        self.assertEqual(self.visible(),[])
        self.assertFalse(candidate_status(self.store,self.scope,self.key())["active_now"])
        self.submit("first","v2","service-c")
        self.decision("first","v2")
        self.assertEqual(self.visible()[0]["to_id"],"service-c")
        removed=self.decision("first","v2",action="minimize",version=2)
        self.assertTrue(removed["active_membership_removed"])
        self.assertFalse(removed["physical_erasure"])
        self.assertEqual(self.visible(),[])
        self.assertEqual(len(graph_page(self.store,self.scope)["items"]),1)

    def test_source_withdrawal_and_grant_removal_fail_closed(self):
        self.declare()
        self.submit()
        self.decision()
        old_scope=self.scope
        narrower={**self.grant,"memory_grants":[g for g in self.grant["memory_grants"] if g["occurrence_id"]!="first"]}
        self.scope=self.authorize(narrower)
        self.assertEqual(self.visible(),[])
        self.scope=old_scope
        key={k:v for k,v in self.key().items() if k!="destination"}
        retire(self.store,self.scope,{**key,"action":"withdraw","confirm":True})
        self.assertEqual(self.visible(),[])
        self.assertEqual(self.submit()["status"],"held")

    def test_bitemporal_visibility(self):
        self.declare()
        pending=self.submit()
        self.decision()
        self.assertEqual(self.visible(known_at=pending["created_at"]),[])
        self.assertEqual(len(self.visible()),1)
        with self.assertRaises(ValueError):
            self.visible(known_at="2020-01-01T00:00:00")
        with self.assertRaises(ValueError):
            self.visible(known_at="9999-01-01T00:00:00+00:00")

    def test_validity_and_retention_propagation(self):
        self.add_grant("expired",retain_until="2000-01-01")
        self.add_grant("future",valid_from="9998-01-01",valid_to="9999-01-01")
        self.scope=self.authorize()
        self.declare("expired")
        self.declare("future")
        self.assertEqual(self.submit("expired")["status"],"held")
        self.assertEqual(self.submit("future")["status"],"held")
        self.assertEqual(self.visible(),[])
        self.add_grant("dated",valid_from="2001-01-01",valid_to="9998-01-01",retain_until="9997-01-01")
        self.scope=self.authorize()
        self.declare("dated")
        row=self.submit("dated")
        self.assertEqual(row["retain_until"],"9997-01-01")
        self.decision("dated")
        self.assertEqual(self.visible(effective_on="2000-01-01"),[])
        self.assertEqual(len(self.visible()),1)

    def test_conflict_holds_accepted_memory(self):
        self.declare()
        self.submit()
        self.decision()
        self.add_grant("contradiction",polarity="negative")
        self.scope=self.authorize()
        self.declare("contradiction")
        self.assertEqual(self.visible(),[])
        self.assertFalse(candidate_status(self.store,self.scope,self.key())["active_now"])


    def approval_body(self,occ="first"):
        key=self.key(occ)
        p=preview(self.store,self.scope,{**key,"action":"accept"})
        return {**key,"action":"accept","revision":p["revision"],"preview_token":p["preview_token"],
            "operation_key":"fixture-approve","confirm":True}

    def test_concurrent_approval_receipt_and_outbox_restart(self):
        self.declare()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:self.submit(),range(6)))
        self.assertEqual(sum(x["created"] for x in results),1)
        body=self.approval_body()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:decide(self.store,self.scope,body),range(6)))
        self.assertEqual(sum(not x["idempotent_replay"] for x in results),1)
        self.assertEqual(len({x["memory_id"] for x in results}),1)
        self.store=HumanIdentityStore(self.store.db_path)
        self.assertEqual(len(self.visible()),1)
        events=notifications(self.store,self.scope,"memory-owner")["items"]
        self.assertEqual(len(events),1)
        ack={**self.key(),"event_id":events[0]["event_id"],"confirm":True}
        self.assertFalse(acknowledge(self.store,self.scope,ack)["idempotent_replay"])
        self.assertTrue(acknowledge(self.store,self.scope,ack)["idempotent_replay"])
        self.assertEqual(notifications(self.store,self.scope,"memory-owner")["items"],[])
        self.assertTrue(decide(self.store,self.scope,body)["idempotent_replay"])
        with self.assertRaises(ValueError):
            decide(self.store,self.scope,{**body,"revision":2})

    def test_atomic_intake_and_approval_faults(self):
        self.declare()
        with self.store.connect() as c:
            c.execute("""CREATE TRIGGER fixture_fail_intake BEFORE INSERT ON technical_memory_event
                BEGIN SELECT RAISE(ABORT,'fixture fault'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.submit()
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM technical_memory_item").fetchone()[0],0)
            c.execute("DROP TRIGGER fixture_fail_intake")
        self.submit()
        body=self.approval_body()
        with self.store.connect() as c:
            c.execute("""CREATE TRIGGER fixture_fail_outbox BEFORE INSERT ON technical_memory_outbox
                BEGIN SELECT RAISE(ABORT,'fixture fault'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            decide(self.store,self.scope,body)
        self.assertEqual(candidate_status(self.store,self.scope,self.key())["status"],"pending")
        self.assertEqual(self.visible(),[])
        with self.store.connect() as c:
            c.execute("DROP TRIGGER fixture_fail_outbox")
        self.store=HumanIdentityStore(self.store.db_path)
        self.assertEqual(decide(self.store,self.scope,body)["status"],"accepted")

    def test_unsupported_predicate_durable_hold(self):
        self.add_grant("unknown",hold="unsupported_predicate")
        self.grant["declarations"][-1]["predicate"]="unsupported-tech"
        self.scope=self.authorize()
        self.declare("unknown")
        result=self.submit("unknown",predicate="unsupported-tech")
        self.assertEqual(result["status"],"held")
        self.assertTrue(result["created"])
        self.assertFalse(self.submit("unknown",predicate="unsupported-tech")["created"])
        self.assertEqual(candidates(self.store,self.scope,"memory-owner")["items"][0]["reason"],"unsupported_predicate")
        self.assertEqual(self.visible(),[])

    def test_preview_scope_and_revocation_fence(self):
        self.declare()
        self.submit()
        body=self.approval_body()
        denied={**self.grant,"actions":["memory_view"]}
        with self.assertRaises(PermissionError):
            decide(self.store,self.authorize(denied),body)
        changed={**self.grant,"memory_grants":[{**g,"permission_ref":"changed"} for g in self.grant["memory_grants"]]}
        with self.assertRaises(PermissionError):
            decide(self.store,self.authorize(changed),body)
        key={k:v for k,v in self.key().items() if k!="destination"}
        retire(self.store,self.scope,{**key,"action":"withdraw","confirm":True})
        with self.assertRaises(ValueError):
            decide(self.store,self.scope,body)
        self.assertEqual(self.visible(),[])

    def test_pagination_history_and_reconciliation(self):
        self.declare()
        self.declare("second")
        self.submit()
        self.submit("second")
        self.decision()
        self.decision("second")
        self.declare("first","v2")
        self.submit("first","v2","service-c")
        self.decision("first","v2")
        a=lookup(self.store,self.scope,"memory-owner",limit=1)
        self.assertIsNotNone(a["next"])
        b=lookup(self.store,self.scope,"memory-owner",after=a["next"],limit=1)
        self.assertIsNone(b["next"])
        self.assertNotEqual(a["items"][0]["memory_id"],b["items"][0]["memory_id"])
        metrics=reconciliation(self.store,self.scope,"memory-owner")
        self.assertEqual(metrics["eligible_unique_assertions"],2)
        self.assertEqual(metrics["accepted_eligible_unique_assertions"],2)
        self.assertEqual(metrics["eligible_conversion_rate"],1)
        self.assertEqual(sum(metrics["states"].values()),metrics["grant_count"])
        self.assertEqual([x["status"] for x in history(self.store,self.scope,self.key())["events"]],["pending","accepted"])
        with self.assertRaises(ValueError):
            lookup(self.store,self.scope,"memory-owner",limit=101)

    def test_integrity_holds_corrupt_event(self):
        self.declare()
        self.submit()
        self.decision()
        with self.store.connect() as c:
            c.execute("UPDATE technical_memory_event SET reason='corrupted' WHERE revision=2")
        self.assertEqual(self.visible(),[])
        self.assertEqual(notifications(self.store,self.scope,"memory-owner")["items"],[])
        self.assertEqual(reconciliation(self.store,self.scope,"memory-owner")["findings"]["candidate_event_mismatch"],1)

    def test_notification_revocation_and_cross_scope(self):
        self.declare()
        self.submit()
        self.decision()
        event=notifications(self.store,self.scope,"memory-owner")["items"][0]
        other={**self.grant,"project":"other-project"}
        scope=self.authorize(other,"other-project")
        self.assertEqual(lookup(self.store,scope,"memory-owner")["items"],[])
        self.assertEqual(notifications(self.store,scope,"memory-owner")["items"],[])
        key={k:v for k,v in self.key().items() if k!="destination"}
        retire(self.store,self.scope,{**key,"action":"withdraw","confirm":True})
        self.assertEqual(notifications(self.store,self.scope,"memory-owner")["items"],[])
        with self.assertRaises(PermissionError):
            acknowledge(self.store,self.scope,{**self.key(),"event_id":event["event_id"],"confirm":True})

    def test_additive_memory_schema_two_startups(self):
        self.declare()
        self.submit()
        self.decision()
        with self.store.connect() as c:
            c.execute("DROP TABLE technical_memory_outbox")
            c.execute("DROP TABLE technical_memory_decision_receipt")
            c.execute("DROP TABLE technical_memory_hold")
        for _ in range(2):
            self.store=HumanIdentityStore(self.store.db_path)
            self.assertEqual(len(self.visible()),1)
            self.assertEqual(reconciliation(self.store,self.scope,"memory-owner")["findings"]["missing_acceptance_notification"],1)
            self.assertEqual(notifications(self.store,self.scope,"memory-owner")["items"],[])
            with self.store.connect() as c:
                self.assertEqual(c.execute("PRAGMA quick_check").fetchone()[0],"ok")

    def test_http_declared_link_to_memory_receipt_and_lookup(self):
        from io import BytesIO
        from services.identity.msc_identity_enrollment_api import post,get,PREFIX
        active=self
        class Handler:
            def __init__(self,body=None):
                raw=json.dumps(body).encode() if body is not None else b""
                self.headers={"Authorization":"Bearer "+active.token,"Content-Type":"application/json",
                    "Content-Length":str(len(raw))}
                self.rfile=BytesIO(raw)
                self.close_connection=False
            def json(self,status,payload):
                return status,payload
        project=self.grant["project"]
        key=self.key()
        base={**key,"project":project}
        with patch.dict(os.environ,{"MSC_TECHNICAL_RELATIONSHIP_GRANTS":json.dumps([self.grant])}):
            reference={k:v for k,v in base.items() if k!="destination"}
            reference.update(schema="MSC-TECHNICAL-REFERENCE-1.0",kind="service_dependency",
                from_id="service-a",to_id="service-b",confirm=True)
            code,_=post(Handler(reference),self.store,PREFIX+"technical/reference")
            self.assertEqual(code,200)
            code,result=post(Handler({**base,"predicate":"depends_on","from_id":"service-a",
                "to_id":"service-b","confirm":True}),self.store,PREFIX+"technical/memory/intake")
            self.assertEqual(code,200)
            self.assertEqual(result["result"]["status"],"pending")
            code,p=post(Handler({**base,"action":"accept"}),self.store,PREFIX+"technical/memory/preview")
            self.assertEqual(code,200)
            code,accepted=post(Handler({**base,"action":"accept","revision":1,"confirm":True,
                "preview_token":p["result"]["preview_token"],"operation_key":"fixture-http"}),
                self.store,PREFIX+"technical/memory/decide")
            self.assertEqual(code,200)
            code,found=get(Handler(),self.store,PREFIX+"technical/memory/lookup",
                "project="+project+"&destination=memory-owner")
            self.assertEqual(code,200)
            self.assertEqual(found["result"]["items"][0]["memory_id"],accepted["result"]["memory_id"])
            self.assertEqual(found["result"]["items"][0]["provenance"][0]["source_revision"],"v1")


if __name__=="__main__":
    unittest.main()
