import unittest
from services.system.msc_master_compatibility import (
    CompatibilityError, compatibility_report, negotiate,
)


class MasterCompatibilityTests(unittest.TestCase):
    def test_legacy_and_explicit_adapters(self):
        route = "/api/brain/cycle"
        legacy = negotiate(route, "server_integrated", {})
        explicit = negotiate(route, "server_runtime", {"contract_revision": 1, "goal": "fixture",
                             "capability_id": "brain.cycle", "adapter_revision": "native-brain-cycle-v1"})
        self.assertEqual(legacy["mode"], "legacy_unversioned")
        self.assertEqual(explicit["mode"], "explicit")
        self.assertFalse(explicit["grants_authority"])
        self.assertEqual(compatibility_report("server")["items"], [])

    def test_incompatible_never_falls_back(self):
        for body in ({"contract_revision": 2}, {"contract_revision": "1"},
                     {"contract_revision": True}, {"contract_revision": None},
                     {"capability_id": "brain.feedback"}, {"adapter_revision": "unknown"}):
            with self.assertRaises(CompatibilityError) as error:
                negotiate("/api/brain/cycle", "server_runtime", body)
            self.assertFalse(error.exception.receipt()["dispatch_performed"])
        with self.assertRaises(CompatibilityError):
            negotiate("/api/brain/cycle", "server", {})
