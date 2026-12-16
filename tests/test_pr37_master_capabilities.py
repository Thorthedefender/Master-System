import unittest
from dataclasses import replace

from services.system.msc_master_capabilities import CapabilityRegistry, REGISTRY


class CapabilityCatalogTests(unittest.TestCase):
    def test_duplicate_shadow_route_revision_and_orphan(self):
        original = REGISTRY.by_id["brain.cycle"]
        for items in ((original, original), (original, replace(original, capability_id="other")),
                      (replace(original, revision=2),),
                      (replace(original, prerequisites=("missing.db",)),),
                      (replace(original, minimum_layer=0),)):
            with self.assertRaises(ValueError):
                CapabilityRegistry(items)

    def test_resolution_retirement_and_profile(self):
        self.assertEqual(REGISTRY.for_route("POST", "/api/brain/cycle", "server_runtime").capability_id, "brain.cycle")
        for ref, profile, revision in (("shadow", "server_runtime", 1),
                                        ("brain.cycle", "server", 1),
                                        ("brain.cycle", "server_runtime", 2),
                                        ("brain.cycle", "server_runtime", True),
                                        ("master.runs", "server_runtime", 1)):
            with self.assertRaises(ValueError):
                REGISTRY.resolve(ref, profile, revision=revision)

    def test_skill_references_never_grant_authority(self):
        for ref, status in ((None, "unbound"), ("arbitrary", "unknown"),
                            ("master.runs", "retired"), ("brain.cycle", "active")):
            evidence = REGISTRY.reference_evidence(ref)
            self.assertEqual(evidence["status"], status)
            self.assertFalse(evidence["scheduling_allowed"])
            self.assertFalse(evidence["invocation_allowed"])
        report = REGISTRY.report("server")
        self.assertFalse(report["grants_authority"])
        self.assertTrue(all(not item["scheduling_allowed"] for item in report["items"]))
