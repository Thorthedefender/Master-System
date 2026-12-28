"""PR37-007: immutable read-only descriptor evidence, never invocation authority."""
from dataclasses import replace
import unittest
from services.system.msc_master_capabilities import Capability, CapabilityRegistry, REGISTRY
from services.system.msc_master_ownership import ENTRYPOINTS

BASE = Capability("fixture.read", 1, "GET", "/api/fixture/read", 0, (), "inspection_only")


class CapabilityCatalogClosureTests(unittest.TestCase):
    def test_invalid_id_and_method_types_have_typed_denial(self):
        for change in ({"capability_id": None}, {"capability_id": []},
                       {"method": []}, {"method": 2}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "invalid_capability_descriptor"):
                CapabilityRegistry((replace(BASE, **change),))

    def test_invalid_route_shapes_are_not_catalogued(self):
        for route in (None, "/api/", "/api/fixture read", "/api/fixture?x=1",
                      "/api/fixture#marker", "/api//fixture", "/api/fixture/../read"):
            with self.subTest(route=route), self.assertRaisesRegex(ValueError, "invalid_capability_descriptor"):
                CapabilityRegistry((replace(BASE, route=route),))

    def test_permission_label_is_immutable_bounded_metadata(self):
        for label in ({"claim": "mutable"}, ["mutable"], 1, " ", "a"*81, "label\nline"):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "invalid_capability_descriptor"):
                CapabilityRegistry((replace(BASE, permission_requirement=label),))

    def test_invalid_prerequisite_types_and_duplicates_have_typed_denial(self):
        for prerequisites in (["master.db"], ([],), ({},), (None,),
                              ("master.db", "master.db"), ("absent.db",)):
            with self.subTest(prerequisites=prerequisites), self.assertRaisesRegex(ValueError, "invalid_capability_prerequisite"):
                CapabilityRegistry((replace(BASE, prerequisites=prerequisites),))

    def test_catalog_indexes_cannot_be_reassigned_or_modified(self):
        registry = CapabilityRegistry((BASE,))
        with self.assertRaises(AttributeError):
            registry.by_id = {}
        with self.assertRaises(AttributeError):
            registry.by_route = {}
        with self.assertRaises(TypeError):
            registry.by_id["fixture.other"] = BASE
        with self.assertRaises(TypeError):
            registry.by_route[("GET", "/api/fixture/other")] = BASE

    def test_actual_catalog_reports_only_descriptive_evidence_across_profiles(self):
        for entrypoint in ENTRYPOINTS:
            report = REGISTRY.report(entrypoint)
            self.assertFalse(report["grants_authority"])
            self.assertFalse(report["complete_project_catalog"])
            self.assertEqual(len(report["items"]), len(REGISTRY.by_id))
            self.assertEqual(len({row["capability_id"] for row in report["items"]}),len(report["items"]))
            for row in report["items"]:
                self.assertFalse(row["scheduling_allowed"])
                self.assertFalse(row["permission_verified"])
                evidence = REGISTRY.reference_evidence(row["capability_id"])
                self.assertFalse(evidence["scheduling_allowed"])
                self.assertFalse(evidence["invocation_allowed"])
                self.assertFalse(evidence["permission_verified"])
        for ref in (None,"fixture.unknown",{},123):
            evidence = REGISTRY.reference_evidence(ref)
            self.assertFalse(evidence["scheduling_allowed"])
            self.assertFalse(evidence["invocation_allowed"])

    def test_duplicate_ids_and_routes_and_unsupported_revision_are_held(self):
        for descriptor in (BASE, replace(BASE, capability_id="fixture.other"),
                           replace(BASE, route="/api/fixture/other")):
            with self.subTest(descriptor=descriptor), self.assertRaisesRegex(ValueError, "duplicate_capability"):
                CapabilityRegistry((BASE, descriptor))
        for revision in (True, 0, 2, "1"):
            with self.subTest(revision=revision), self.assertRaisesRegex(ValueError, "invalid_capability_descriptor"):
                CapabilityRegistry((replace(BASE, revision=revision),))
