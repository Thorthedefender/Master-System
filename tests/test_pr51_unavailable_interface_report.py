"""PR37-042: local non-authorizing metadata only; no Lab code or operation."""
import json
import unittest
from services.system import msc_master_lab_registry as catalog


class UnavailableInterfaceReportTests(unittest.TestCase):
    def test_invalid_policy_retains_explicit_unavailable_evidence(self):
        for raw in ("invalid", "null", "{}"):
            with self.subTest(raw=raw):
                report=catalog.registry_report(environ={catalog.APPROVAL_ENV:raw})
                self.assertEqual(report["status"],"invalid_approval_policy")
                self.assertEqual(report["items"],[])
                self.assertIsNone(report["registry_revision"])
                self.assertEqual(report["availability_reason"],"lab_runtime_not_implemented")
                self.assertFalse(report["live_discovery_performed"])
                self.assertFalse(report["runtime_available"])
                self.assertFalse(report["dispatch_allowed"])
                self.assertFalse(report["sandbox_control_allowed"])
                self.assertFalse(report["grants_authority"])

    def test_fixed_descriptor_has_no_writable_instance_dictionary(self):
        descriptor=next(iter(catalog.DESCRIPTORS.values()))
        self.assertFalse(hasattr(descriptor,"__dict__"))
        with self.assertRaises((AttributeError,TypeError)):
            descriptor.purpose="fixture"
        self.assertFalse(hasattr(descriptor,"__dict__"))

    def test_report_is_detached_from_fixed_declaration(self):
        # Local in-memory policy supplies only a declared proposed descriptor;
        # no environment, credential, configuration or authority is changed.
        key=next(iter(catalog.DESCRIPTORS))
        env={catalog.APPROVAL_ENV:json.dumps([{"capability_id":key,"revision":1}])}
        first=catalog.registry_report(environ=env)
        original=catalog.registry_report(environ=env)
        first["items"][0]["data_fields"].clear()
        first["items"][0]["allowed_scenarios"].clear()
        first["items"][0]["budget_ceiling"].clear()
        self.assertEqual(catalog.registry_report(environ=env),original)

    def test_invalid_policy_output_never_echoes_private_marker(self):
        marker="synthetic-private-marker"
        report=catalog.registry_report(environ={catalog.APPROVAL_ENV:marker})
        self.assertNotIn(marker,json.dumps(report))
        self.assertEqual(report["items"],[])
        self.assertFalse(report["grants_authority"])

    def test_local_empty_and_declared_reports_never_claim_live_discovery(self):
        key=next(iter(catalog.DESCRIPTORS))
        for env in ({},{catalog.APPROVAL_ENV:json.dumps([{"capability_id":key,"revision":1}])}):
            with self.subTest(count=len(env)):
                report=catalog.registry_report(environ=env)
                self.assertEqual(report["availability_reason"],"lab_runtime_not_implemented")
                self.assertFalse(report["live_discovery_performed"])
                self.assertFalse(report["grants_authority"])
                self.assertFalse(report["runtime_available"])
