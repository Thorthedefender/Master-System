import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_enrollment import authorize
from services.identity.msc_identity_store import HumanIdentityStore
from test_pr36_identity_enrollment import TOKEN, ALL, source, grant, registration

class CrossNodeReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=HumanIdentityStore(Path(tmp.name)/"fixture.db")
        self.e=self.store.enrollment
        sources=[source("a","subject-a",reference_ids=["calendar-a"]),
                 source("b","subject-b",reference_ids=["financial-b"])]
        self.env=patch.dict("os.environ",{"MSC_IDENTITY_ENROLLMENT_GRANTS":json.dumps([
            grant(sources=sources,actions=ALL+["validate_reference"],privacy=("subject-a","subject-b"))])})
        self.env.start();self.addCleanup(self.env.stop)
        self.scope=authorize("Bearer "+TOKEN,"fixture-project")
        self.ids={}
        for key,ref in (("a","calendar-a"),("b","financial-b")):
            reg=self.e.register(self.scope,registration(key,name="Identical Fixture Label"))
            ident=reg["identity_id"]
            self.e.review(self.scope,ident,"confirm",reg["revision"],"confirm-"+key)
            self.e.associate(self.scope,key,ref,[{"identity_id":ident,"role":"subject"}])
            self.ids[key]=(ident,self.e.get(self.scope,ident)["revision"])
    def review(self,key="a",ref="calendar-a",**override):
        ident,revision=self.ids[key]
        args=dict(expected_subject_id=ident,expected_subject_revision=revision)
        return self.e.validate_reference(self.scope,key,ref,**dict(args,**override))
    def test_distinct_same_label_references(self):
        calendar=self.review()
        financial=self.review("b","financial-b")
        self.assertEqual(calendar["state"],"review_required")
        self.assertEqual(financial["state"],"review_required")
        self.assertNotEqual(calendar["review_sha256"],financial["review_sha256"])
        self.assertEqual(calendar,self.review())
        self.assertFalse(calendar["grants_authority"])
        self.assertFalse(calendar["downstream_projection"])
        self.assertNotIn("Identical Fixture Label",str(calendar))
    def test_wrong_expected_identity_or_revision_holds(self):
        other,rev=self.ids["b"]
        self.assertEqual(self.review(expected_subject_id=other,expected_subject_revision=rev)["state"],"held")
        self.assertEqual(self.review(expected_subject_revision=999)["state"],"held")
    def test_changed_revision_holds(self):
        ident,rev=self.ids["a"]
        self.e.rename(self.scope,ident,"Revised Fixture Label",rev,"rename-a")
        self.assertEqual(self.review()["state"],"held")
        new=self.e.get(self.scope,ident)["revision"]
        self.assertEqual(self.review(expected_subject_revision=new)["state"],"review_required")
    def test_unpinned_existing_contract_preserved(self):
        result=self.e.validate_reference(self.scope,"a","calendar-a")
        self.assertEqual(result["state"],"confirmed")
        self.assertEqual(result["primary_subject"],self.ids["a"][0])
        with self.assertRaises(ValueError):
            self.review(expected_subject_revision=True)
    def test_withdrawn_reference_does_not_change_other_review(self):
        other=self.review("b","financial-b")
        ident,_=self.ids["a"]
        preview=self.e.privacy_preview(self.scope,ident,"withdraw")
        self.e.privacy_commit(self.scope,ident,"withdraw",preview["preview_token"],"withdraw-a")
        self.assertEqual(self.review()["state"],"held")
        self.assertEqual(self.review("b","financial-b"),other)
