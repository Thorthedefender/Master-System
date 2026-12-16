import json
import unittest

from services.system.msc_master_lab_registry import APPROVAL_ENV, registry_report, approved_descriptors
from services.system.msc_master_inventory import component_inventory


class LabRegistryTests(unittest.TestCase):
    def test_default_no_approved_capability_and_no_runtime(self):
        report=registry_report(environ={})
        self.assertEqual(report["items"],[])
        self.assertFalse(report["runtime_available"])
        self.assertFalse(report["dispatch_allowed"])

    def test_only_explicit_approved_descriptor_discovered(self):
        env={APPROVAL_ENV:json.dumps([{"capability_id":"lab.synthetic-simulation","revision":1}])}
        report=registry_report(environ=env)
        self.assertEqual([r["capability_id"] for r in report["items"]],["lab.synthetic-simulation"])
        self.assertEqual(report,registry_report(environ=env))
        self.assertFalse(report["items"][0]["runtime_available"])
        self.assertNotIn("endpoint",report["items"][0])
        self.assertFalse(report["grants_authority"])

    def test_invalid_policy_fails_closed_in_full(self):
        good={"capability_id":"lab.synthetic-simulation","revision":1}
        for policy in ([good,good],[good,{"capability_id":"lab.unknown","revision":1}],
                       [{**good,"revision":True}],[{**good,"endpoint":"http://example.invalid"}]):
            env={APPROVAL_ENV:json.dumps(policy)}
            with self.subTest(policy=policy):
                self.assertEqual(registry_report(environ=env)["items"],[])
                with self.assertRaises(ValueError):
                    approved_descriptors(environ=env)

    def test_inventory_does_not_promote_lab_placeholder(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            env={APPROVAL_ENV:json.dumps([{"capability_id":"lab.invariant-check","revision":1}])}
            row=next(r for r in component_inventory("server",root,environ=env)["components"] if r["id"]=="ai-lab-future")
            self.assertEqual(row["approved_planning_count"],1)
            self.assertFalse(row["implemented"])
            self.assertFalse(row["configured"])
            self.assertFalse(row["dispatch_allowed"])
