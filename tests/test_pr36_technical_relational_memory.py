"""Synthetic scoped relational memory fixtures; never reads a live corpus."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_technical_relationships import authorize_technical, declare, retire, graph_page
from services.relational.msc_technical_relational_memory import intake, decide, lookup, candidate_status


class TechnicalMemoryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=HumanIdentityStore(Path(temp.name)/"memory-fixture.sqlite3")
        self.token="technical-memory-fixture-"+"x"*32
        self.grant={"token_sha256":hashlib.sha256(self.token.encode()).hexdigest(),
            "project":"project-fixture","principal":"principal-fixture",
            "actions":["declare","view_graph","withdraw","memory_intake","memory_review","memory_view","memory_remove"],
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
        return decide(self.store,scope or self.scope,{**self.key(occ,revision),"action":action,
            "revision":version,"confirm":True})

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


if __name__=="__main__":
    unittest.main()
