import unittest
from services.fabric.msc_domain_reasoning import inspect
from test_pr37_domain_reasoning import req

class DomainRequestDenials(unittest.TestCase):
    def test_legacy_invalid_observations_held(self):
        for raw in ([], 'data', None, 12):
            with self.subTest(raw=type(raw)), self.assertRaises(ValueError):
                inspect(raw,False)
    def test_legacy_invalid_scope_marker_held(self):
        for scope in ('true', 1, None, {}):
            with self.subTest(scope=type(scope)), self.assertRaises(ValueError):
                inspect({},scope)
    def test_typed_domain_does_not_grant_authority(self):
        r=inspect(req('identity',{'person_ref':'fixture','reported_identity':'test'}), True)
        self.assertFalse(r['grants_authority'])
        self.assertFalse(r['identity_confirmed'])
        self.assertTrue(r['review_hold'])
