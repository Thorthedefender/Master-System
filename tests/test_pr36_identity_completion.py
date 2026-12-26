"""Synthetic enrollment checkpoint, revocation, migration and API fixtures."""
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_identity_enrollment import authorize
from services.identity.msc_identity_enrollment_api import post, get
from ops.maintenance.msc_identity_enrollment_audit import audit
from tests.test_pr36_identity_enrollment import TOKEN, ALL, Handler, grant, source, registration


class IdentityCompletionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"identity.sqlite3"
        self.store=HumanIdentityStore(self.path)
        self.e=self.store.enrollment
        self.sources=[source("a",reference_ids=["ref-a"],participant_subject_keys=["subject-b"]),
                      source("b","subject-b"),source("c","subject-c")]
        self.grant=grant(sources=self.sources,actions=ALL+["validate_reference"])
        env=patch.dict(os.environ,{"MSC_IDENTITY_ENROLLMENT_GRANTS":json.dumps([self.grant])})
        env.start()
        self.addCleanup(env.stop)
        self.scope=authorize("Bearer "+TOKEN,"fixture-project")

    def confirm(self,key):
        r=self.e.register(self.scope,registration(key))
        self.e.review(self.scope,r["identity_id"],"confirm",r["revision"],"confirm-"+key)
        return r["identity_id"]

    def bundle(self):
        return {"schema":"MSC-IDENTITY-ENROLLMENT-IMPORT-1.0",
                "records":[registration(x) for x in ("a","b","c")]}

    def test_checkpoint_resume_after_reopen_and_old_position_replay(self):
        bundle=self.bundle()
        preview=self.e.import_preview(self.scope,bundle)
        first=self.e.import_checkpoint(self.scope,bundle,preview["preview_token"],"batch",0,1)
        self.assertEqual(first["next_index"],1)
        reopened=HumanIdentityStore(self.path).enrollment
        replay=reopened.import_checkpoint(self.scope,bundle,preview["preview_token"],"batch",0,1)
        self.assertEqual(replay["next_index"],1)
        final=reopened.import_checkpoint(self.scope,bundle,preview["preview_token"],"batch",1,2)
        self.assertTrue(final["complete"])
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM identity_enrollment").fetchone()[0],3)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM identity_enrollment_import_member").fetchone()[0],3)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM identity_enrollment_event").fetchone()[0],3)

    def test_checkpoint_rejects_changed_grant_and_payload(self):
        bundle=self.bundle()
        preview=self.e.import_preview(self.scope,bundle)
        self.e.import_checkpoint(self.scope,bundle,preview["preview_token"],"batch",0,1)
        changed={**self.grant,"sources":self.sources[:1]}
        with patch.dict(os.environ,{"MSC_IDENTITY_ENROLLMENT_GRANTS":json.dumps([changed])}):
            scope=authorize("Bearer "+TOKEN,"fixture-project")
            with self.assertRaises(ValueError):
                self.e.import_checkpoint(scope,bundle,preview["preview_token"],"batch",1,1)
        with self.assertRaises(ValueError):
            self.e.import_checkpoint(self.scope,{**bundle,"records":bundle["records"][:2]},preview["preview_token"],"batch",1,1)

    def test_reference_held_after_withdrawal(self):
        a=self.confirm("a")
        b=self.confirm("b")
        self.e.associate(self.scope,"a","ref-a",[{"identity_id":a,"role":"subject"},{"identity_id":b,"role":"participant"}])
        valid=self.e.validate_reference(self.scope,"a","ref-a")
        self.assertEqual(valid["subjects"],[a])
        self.assertEqual(valid["participants"],[b])
        preview=self.e.privacy_preview(self.scope,a,"withdraw")
        self.e.privacy_commit(self.scope,a,"withdraw",preview["preview_token"],"withdraw")
        held=self.e.validate_reference(self.scope,"a","ref-a")
        self.assertEqual(held["state"],"held")
        self.assertEqual(held["subjects"],[])
        self.assertEqual(held["participants"],[])

    def test_pages_redaction_and_aggregate(self):
        for k in ("a","b","c"):
            self.confirm(k)
        seen=[]
        after=""
        while True:
            page=self.e.page(self.scope,after=after,limit=1,export=True)
            for item in page["items"]:
                self.assertEqual(set(item),{"identity_id","kind","state","revision"})
                seen.append(item["identity_id"])
            after=page["next_after"]
            if after is None:
                break
        self.assertEqual(len(set(seen)),3)
        self.assertEqual(self.e.reconciliation(self.scope)["current_confirmed"],3)

    def test_legacy_rows_survive_two_installs_and_audit(self):
        self.store.create_person("Synthetic legacy",person_id="legacy-fixture")
        before=self.store.list_people()
        for _ in range(2):
            reopened=HumanIdentityStore(self.path)
            self.assertEqual(reopened.list_people(),before)
            with reopened.connect() as c:
                report=audit(c)
                self.assertTrue(report["integrity_ok"])
                self.assertEqual(report["foreign_key_violations"],0)
                self.assertTrue(all(n==0 for n in report["findings"].values()))
                self.assertFalse(report["legacy_consent_certified"])

    def test_api_scope_bad_json_and_unavailable(self):
        h=Handler(auth="Bearer "+TOKEN)
        self.assertEqual(get(h,self.store,"/api/identity/enrollment/page","project=other-project")[0],403)
        self.assertEqual(get(h,self.store,"/api/identity/enrollment/page","project=fixture-project&limit=1000")[0],400)
        h=Handler({"project":"fixture-project",**registration("a")},auth="Bearer "+TOKEN)
        h.headers["Content-Length"]="99999999"
        self.assertEqual(post(h,self.store,"/api/identity/enrollment/register")[0],409)
        with patch.object(self.store,"connect",side_effect=sqlite3.OperationalError("fixture outage")):
            self.assertEqual(get(Handler(auth="Bearer "+TOKEN),self.store,"/api/identity/enrollment/page","project=fixture-project")[0],503)

    def test_no_implicit_identity_or_extra_fields(self):
        r=self.e.register(self.scope,registration("a"))
        self.assertEqual(r["state"],"candidate")
        with self.assertRaises(ValueError):
            self.e.register(self.scope,{**registration("b"),"relationship_inference":"unknown"})
        self.assertEqual(self.e.validate_reference(self.scope,"a","ref-a")["state"],"unresolved")
        self.assertEqual(self.store.list_people(),[])


if __name__=="__main__":
    unittest.main()
