import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_enrollment import authorize
from services.identity.msc_identity_store import HumanIdentityStore
from test_pr36_identity_enrollment import TOKEN, source, grant, registration

class IdentityReviewPageTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.e=HumanIdentityStore(Path(tmp.name)/"identity.db").enrollment
        self.sources=[source("a","subject-a"),source("b","subject-b")]
        self.scope=self.auth(self.sources,("subject-a","subject-b"))
        self.a=self.e.register(self.scope,registration("a"))
        self.b=self.e.register(self.scope,registration("b"))
    def auth(self,sources,privacy=()):
        with patch.dict("os.environ",{"MSC_IDENTITY_ENROLLMENT_GRANTS":json.dumps([grant(sources=sources,privacy=privacy)])}):
            return authorize("Bearer "+TOKEN,"fixture-project")
    def test_minimal_scope_exact_count(self):
        first=self.e.review_enrollment_page(self.scope,limit=1,state="candidate")
        self.assertEqual(first["total"],2)
        self.assertNotIn("display_label",first["items"][0])
        second=self.e.review_enrollment_page(self.scope,limit=1,offset=1,snapshot=first["snapshot"],state="candidate")
        self.assertNotEqual(first["items"],second["items"])
        smaller=self.auth(self.sources[:1])
        self.assertEqual(self.e.review_enrollment_page(smaller,state="candidate")["total"],1)
        self.assertEqual(self.e.review_enrollment_page(smaller,snapshot=first["snapshot"],state="candidate")["status"],"held")
    def test_revision_changes_hold_old_snapshot(self):
        first=self.e.review_enrollment_page(self.scope)
        self.e.review(self.scope,self.a["identity_id"],"confirm",self.a["revision"],"review-a")
        self.assertEqual(self.e.review_enrollment_page(self.scope,snapshot=first["snapshot"])["status"],"held")
