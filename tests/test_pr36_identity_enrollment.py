"""Synthetic consent-scope regressions; no real people or source files."""
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_identity_enrollment import authorize, normalize
from services.identity.msc_identity_enrollment_api import post, get


TOKEN="synthetic-test-token-"+"x"*40
ALL=["enroll","review","associate","alias","correct","withdraw","delete","import","view","view_label","expire"]


def source(key,subject="subject-a",kind="person",**extra):
    return {"source_id":key,"registration_key":"reg-"+key,"consent_ref":"consent-"+key,
            "kind":"authorized_import","identity_kind":kind,"subject_key":subject,**extra}


def grant(project="fixture-project",principal="fixture-principal",sources=(),actions=ALL,privacy=("subject-a",)):
    return {"token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),"project":project,"principal":principal,
            "actions":list(actions),"sources":list(sources),"privacy_subject_keys":list(privacy)}


def registration(key,kind="person",name="Fixture Label",**extra):
    return {"source_id":key,"registration_key":"reg-"+key,"kind":kind,"display_label":name,**extra}


class Handler:
    def __init__(self,body=None,auth=None):
        raw=json.dumps(body or {}).encode()
        self.headers={"Content-Length":str(len(raw)),"Content-Type":"application/json","Authorization":auth}
        self.rfile=io.BytesIO(raw)
        self.close_connection=False

    def json(self,status,body):
        return status,body


class ScopedIdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"identity.sqlite3"
        self.store=HumanIdentityStore(self.path)
        self.e=self.store.enrollment
        self.sources=[source("a",aliases=["Explicit Alias"],reference_ids=["ref-a"],participant_subject_keys=["subject-b"]),
            source("duplicate",reference_ids=["ref-b"]),source("b","subject-b",aliases=["Explicit Alias"]),
            source("entity","technical-entity","entity"),source("external","subject-c",namespace="external-fixture",external_id="opaque-identifier")]
        self.g=grant(sources=self.sources)
        self.env=patch.dict(os.environ,{"MSC_IDENTITY_ENROLLMENT_GRANTS":json.dumps([self.g])})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.scope=authorize("Bearer "+TOKEN,"fixture-project")

    def enroll(self,key,kind="person",**extra):
        result=self.e.register(self.scope,registration(key,kind,**extra))
        ident=result["identity_id"]
        confirmed=self.e.review(self.scope,ident,"confirm",result["revision"],"confirm-"+key)
        return ident,confirmed["revision"]

    def test_default_deny_and_exact_scope(self):
        with patch.dict(os.environ,{"MSC_IDENTITY_ENROLLMENT_GRANTS":"[]"}):
            with self.assertRaises(PermissionError):
                authorize("Bearer "+TOKEN,"fixture-project")
        with self.assertRaises(PermissionError):
            authorize("Bearer "+"z"*40,"fixture-project")
        with self.assertRaises(PermissionError):
            authorize("Bearer "+TOKEN,"other-project")
        with self.assertRaises(PermissionError):
            self.e.register(self.scope,registration("unapproved"))

    def test_minimum_fields_and_entity_type(self):
        with self.assertRaises(ValueError):
            self.e.register(self.scope,{**registration("a"),"inferred_trait":"disallowed"})
        with self.assertRaises(ValueError):
            self.e.register(self.scope,registration("entity","person"))
        ident,_=self.enroll("entity","entity")
        with self.assertRaises(PermissionError):
            self.e.associate(self.scope,"a","ref-a",[{"identity_id":ident,"role":"subject"}])

    def test_registration_dedup_stable_rename_and_normalization(self):
        body=registration("a",name="  Ｆixture  Label ")
        first=self.e.register(self.scope,body)
        second=self.e.register(self.scope,body)
        self.assertEqual(first["identity_id"],second["identity_id"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(normalize(body["display_label"]),"fixture label")
        confirmed=self.e.review(self.scope,first["identity_id"],"confirm",0,"confirm-a")
        renamed=self.e.rename(self.scope,first["identity_id"],"Corrected Label",confirmed["revision"],"rename-a")
        self.assertEqual(renamed["identity_id"],first["identity_id"])
        self.assertEqual(self.e.get(self.scope,first["identity_id"])["display_label"],"Corrected Label")
        with self.assertRaises(ValueError):
            self.e.rename(self.scope,first["identity_id"],"Stale",0,"stale-rename")
        with self.assertRaises(ValueError):
            self.e.register(self.scope,registration("a",name="Different"))

    def test_explicit_canonical_reconciliation_only(self):
        self.store.create_person("Legacy Fixture","self",person_id="legacy-fixture")
        scoped=[source("existing-1",existing_person_id="legacy-fixture"),source("existing-2",existing_person_id="legacy-fixture")]
        with patch.dict(os.environ,{"MSC_IDENTITY_ENROLLMENT_GRANTS":json.dumps([grant(sources=scoped)])}):
            scope=authorize("Bearer "+TOKEN,"fixture-project")
            one=self.e.register(scope,registration("existing-1"))
            two=self.e.register(scope,registration("existing-2"))
            self.assertEqual(one["identity_id"],two["identity_id"])
        self.assertEqual(len(self.store.list_people()),1)
        self.assertNotEqual(one["identity_id"],"legacy-fixture")

    def test_historical_mention_stays_unresolved(self):
        self.store.create_person("Fixture Historical Label","self",person_id="legacy-fixture")
        mention=self.store.register_mention("Fixture Historical Label",source_kind="ingest_artifact",source_ref="fixture-artifact")
        self.assertEqual(mention["status"],"unresolved")
        self.assertIsNone(mention["resolved_person_id"])
        self.assertEqual(self.store.reconcile_mentions_for_reference("Fixture Historical Label"),[])

    def test_explicit_subject_participants_and_collision(self):
        a,_=self.enroll("a")
        b,_=self.enroll("b")
        with self.assertRaises(ValueError):
            self.e.associate(self.scope,"a","ref-a",[{"identity_id":a,"role":"subject"},{"identity_id":b,"role":"subject"}])
        with self.assertRaises(PermissionError):
            self.e.associate(self.scope,"a","unapproved",[{"identity_id":a,"role":"subject"}])
        result=self.e.associate(self.scope,"a","ref-a",[{"identity_id":a,"role":"subject"},{"identity_id":b,"role":"participant"}])
        self.assertEqual(result["participants"],2)
        self.assertEqual(result["subject_count"],1)
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM identity_enrollment_subject WHERE state='active'").fetchone()[0],2)

    def test_alias_opt_in_and_conflict(self):
        a,ar=self.enroll("a")
        b,br=self.enroll("b")
        with self.assertRaises(PermissionError):
            self.e.add_alias(self.scope,a,"a","Not Authorized",ar,"bad-alias")
        self.e.add_alias(self.scope,a,"a","Explicit Alias",ar,"alias-a")
        with self.assertRaisesRegex(ValueError,"alias_collision"):
            self.e.add_alias(self.scope,b,"b","Explicit Alias",br,"alias-b")

    def test_external_namespace_and_collision(self):
        self.enroll("external",namespace="external-fixture",external_id="opaque-identifier")
        with self.assertRaises(PermissionError):
            self.e.register(self.scope,registration("a",namespace="external-fixture",external_id="opaque-identifier"))
        other=source("external-2","subject-other",namespace="external-fixture",external_id="opaque-identifier")
        with patch.dict(os.environ,{"MSC_IDENTITY_ENROLLMENT_GRANTS":json.dumps([grant(principal="other-principal",sources=[other],privacy=[])])}):
            scope=authorize("Bearer "+TOKEN,"fixture-project")
            with self.assertRaisesRegex(ValueError,"ambiguous_identifier"):
                self.e.register(scope,registration("external-2",namespace="external-fixture",external_id="opaque-identifier"))

    def test_merge_split_preserves_association_history(self):
        a,_=self.enroll("a")
        duplicate,_=self.enroll("duplicate")
        self.e.associate(self.scope,"a","ref-a",[{"identity_id":a,"role":"subject"}])
        preview=self.e.merge_preview(self.scope,a,duplicate)
        self.assertEqual(len(preview["association_ids"]),1)
        merged=self.e.merge(self.scope,a,duplicate,preview["preview_token"],"merge-a")
        self.assertEqual(self.e.get(self.scope,a)["state"],"merged")
        self.e.split(self.scope,merged["correction_id"],preview["source_revision"]+1,preview["target_revision"]+1,"split-a")
        with self.store.connect() as c:
            active=c.execute("SELECT identity_id FROM identity_enrollment_subject WHERE state='active'").fetchall()
            self.assertEqual([row[0] for row in active],[a])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM identity_enrollment_subject").fetchone()[0],2)

    def test_withdrawal_deletion_and_no_resurrection(self):
        a,rev=self.enroll("a")
        self.e.add_alias(self.scope,a,"a","Explicit Alias",rev,"alias-a")
        self.e.associate(self.scope,"a","ref-a",[{"identity_id":a,"role":"subject"}])
        preview=self.e.privacy_preview(self.scope,a,"withdraw")
        result=self.e.privacy_commit(self.scope,a,"withdraw",preview["preview_token"],"withdraw-a")
        self.assertEqual(result["active_associations_revoked"],1)
        self.assertEqual(self.e.get(self.scope,a)["state"],"withdrawn")
        with self.assertRaises(PermissionError):
            self.e.register(self.scope,registration("duplicate"))
        with self.assertRaises(PermissionError):
            self.e.associate(self.scope,"a","ref-a",[{"identity_id":a,"role":"subject"}])
        delete=self.e.privacy_preview(self.scope,a,"delete")
        result=self.e.privacy_commit(self.scope,a,"delete",delete["preview_token"],"delete-a")
        self.assertTrue(result["enrollment_label_minimized"])
        self.assertFalse(result["legacy_profiles_sources_backups_deleted"])
        self.assertNotIn("display_label",self.e.get(self.scope,a))
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT display_label,normalized_label FROM identity_enrollment WHERE identity_id=?",(a,)).fetchone()[:],(None,None))
            self.assertEqual(c.execute("SELECT alias_label,normalized_alias FROM identity_enrollment_alias WHERE identity_id=?",(a,)).fetchone()[:],(None,None))

    def test_expiry_and_project_disclosure(self):
        result=self.e.register(self.scope,registration("a"))
        a=result["identity_id"]
        with self.store.connect() as c:
            c.execute("UPDATE identity_enrollment SET expires_at='2000-01-01T00:00:00+00:00' WHERE identity_id=?",(a,))
        self.assertEqual(self.e.expire_candidates(self.scope)["expired"],1)
        self.assertEqual(self.e.get(self.scope,a)["state"],"declined")
        with patch.dict(os.environ,{"MSC_IDENTITY_ENROLLMENT_GRANTS":json.dumps([grant(project="other-project",sources=self.sources)])}):
            other=authorize("Bearer "+TOKEN,"other-project")
            with self.assertRaises(KeyError):
                self.e.get(other,a)
        with patch.dict(os.environ,{"MSC_IDENTITY_ENROLLMENT_GRANTS":json.dumps([grant(sources=[self.sources[0]],actions=["view"])])}):
            minimal=authorize("Bearer "+TOKEN,"fixture-project")
            self.assertNotIn("display_label",self.e.get(minimal,a))

    def test_import_preview_rollback_idempotent_commit_and_invalid_row(self):
        bundle={"schema":"MSC-IDENTITY-ENROLLMENT-IMPORT-1.0","records":[registration("a"),registration("b")]}
        preview=self.e.import_preview(self.scope,bundle)
        self.assertFalse(preview["persistent_writes"])
        self.assertEqual(self.e.inventory(self.scope)["groups"],[])
        first=self.e.import_commit(self.scope,bundle,preview["preview_token"],"import-1")
        replay=self.e.import_commit(self.scope,bundle,preview["preview_token"],"import-1")
        self.assertTrue(replay["idempotent_replay"])
        self.assertEqual(first["identity_ids"],replay["identity_ids"])
        with self.assertRaises(PermissionError):
            self.e.import_preview(self.scope,{"schema":bundle["schema"],"records":[registration("duplicate"),registration("unapproved")]})
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM identity_enrollment").fetchone()[0],2)

    def test_http_fail_closed_and_restart(self):
        body={"project":"fixture-project",**registration("a")}
        status,_=post(Handler(body),self.store,"/api/identity/enrollment/register")
        self.assertEqual(status,403)
        status,response=post(Handler(body,"Bearer "+TOKEN),self.store,"/api/identity/enrollment/register")
        self.assertEqual(status,200)
        ident=response["result"]["identity_id"]
        reopened=HumanIdentityStore(self.path)
        status,response=get(Handler(auth="Bearer "+TOKEN),reopened,"/api/identity/enrollment/record","project=fixture-project&identity_id="+ident)
        self.assertEqual(status,200)
        self.assertEqual(response["result"]["identity_id"],ident)
        with reopened.connect() as c:
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])


if __name__=="__main__":
    unittest.main()
