import datetime
import hashlib
import json
import unittest
from unittest.mock import patch
from services.identity.msc_identity_enrollment import authorize, grant_fingerprint

class GrantWindowTests(unittest.TestCase):
    def setUp(self):
        self.token="synthetic-fixture-token-not-real-00001"
        self.base={"token_sha256":hashlib.sha256(self.token.encode()).hexdigest(),
                   "project":"test-project","principal":"fixture-principal",
                   "actions":["view"],"sources":[]}
    def auth(self,**updates):
        with patch.dict("os.environ",{"MSC_IDENTITY_ENROLLMENT_GRANTS":json.dumps([dict(self.base,**updates)])}):
            return authorize("Bearer "+self.token,"test-project")
    def test_declared_active_window(self):
        scope=self.auth(not_before="2000-01-01T00:00:00Z",expires_at="2099-01-01T00:00:00Z",revoked=False)
        scope.require("view")
        self.assertNotEqual(grant_fingerprint(scope),grant_fingerprint(self.auth()))
        self.assertEqual(grant_fingerprint(scope),grant_fingerprint(self.auth(
            not_before="2000-01-01T01:00:00+01:00",expires_at="2099-01-01T00:00:00+00:00")))
    def test_inactive_windows_and_revocation(self):
        for updates in ({"expires_at":"2000-01-01T00:00:00Z"},{"not_before":"2099-01-01T00:00:00Z"},
                        {"revoked":True},{"not_before":"2099-01-02T00:00:00Z",
                                          "expires_at":"2099-01-01T00:00:00Z"}):
            with self.subTest(updates=updates),self.assertRaises(PermissionError):
                self.auth(**updates)
    def test_malformed_fields_fail_closed(self):
        for updates in ({"expires_at":"2099-01-01"},{"expires_at":None},{"not_before":"garbage"},{"revoked":"false"}):
            with self.subTest(updates=updates),self.assertRaises(PermissionError):
                self.auth(**updates)
    def test_require_rechecks_existing_scope(self):
        from dataclasses import replace
        scope=self.auth(expires_at="2099-01-01T00:00:00Z")
        expired=replace(scope,expires_at=datetime.datetime(2000,1,1,tzinfo=datetime.timezone.utc))
        with self.assertRaises(PermissionError):expired.require("view")
    def test_legacy_declaration_compatibility(self):
        scope=self.auth()
        scope.require("view")
        self.assertIsNone(scope.expires_at)
        with self.assertRaises(PermissionError):scope.require("enroll")
