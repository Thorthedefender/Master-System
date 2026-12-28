"""In-memory HTTP adapter tests over disposable identity records only."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_enrollment_api import post
from services.identity.msc_identity_store import HumanIdentityStore
from test_pr36_identity_enrollment import Handler, TOKEN, grant, source, registration

class GrantAdapterTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=HumanIdentityStore(Path(tmp.name)/"fixture.sqlite3")
        self.base=grant(sources=[source("a")])
    def request(self,**changes):
        with patch.dict("os.environ",{"MSC_IDENTITY_ENROLLMENT_GRANTS":json.dumps([dict(self.base,**changes)])}):
            return post(Handler({"project":"fixture-project",**registration("a")},"Bearer "+TOKEN),
                        self.store,"/api/identity/enrollment/register")
    def test_inactive_grants_do_not_create_records(self):
        for changes in ({"expires_at":"2000-01-01T00:00:00Z"},{"revoked":True},
                        {"not_before":"2099-01-01T00:00:00Z"}):
            with self.subTest(changes=changes):
                status,_=self.request(**changes)
                self.assertEqual(status,403)
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM identity_enrollment").fetchone()[0],0)
    def test_active_declared_window_preserves_ordinary_creation(self):
        status,response=self.request(not_before="2000-01-01T00:00:00Z",
                                     expires_at="2099-01-01T00:00:00Z")
        self.assertEqual(status,200)
        self.assertTrue(response["ok"])
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM identity_enrollment").fetchone()[0],1)
