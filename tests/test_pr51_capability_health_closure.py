"""Read-only health display regression; all evidence explicitly supplied."""
import ast
from pathlib import Path
import unittest
from unittest.mock import patch
from services.system.msc_capability_health import capability_health
from services.system.msc_master_ownership import ENTRYPOINTS, STORES

ROOT = Path(__file__).resolve().parents[1]


class CapabilityHealthClosureTests(unittest.TestCase):
    def report(self, profile="server_integrated", gate=True, storage="present", schema="schema_readable"):
        stores = [name for group in STORES.values() for name in group]
        inventory = {"components": [
            {"id": name, "kind": "native_store", "storage": storage}
            for name in stores
        ] + [{"id": "fixture-service", "kind": "native_service", "health": "healthy",
              "evidence": "synthetic_fixture", "freshness": "current"}]}
        boot = {"stores": [{"store": name, "status": schema} for name in stores],
                "local_mutation_boot_gate_open": gate}
        with patch("services.system.msc_capability_health.component_inventory",
                   side_effect=AssertionError("real inventory called")):
            return capability_health(profile, ".", boot, inventory=inventory)

    def rows(self, **kw):
        result = self.report(**kw)
        self.assertIs(result["grants_authority"], False)
        self.assertIs(result["complete_project_matrix"], False)
        self.assertTrue(all(r["invocation_authorized"] is False and
                            r["live_operation_verified"] is False for r in result["items"]))
        return {r["capability_id"]: r for r in result["items"]}

    def test_malformed_boot_gate_must_not_claim_write_readiness(self):
        for gate in ("false", "true", 1, ["held"], {"held": True}):
            with self.subTest(gate=gate):
                self.assertEqual(self.rows(gate=gate)["world.observe"]["readiness"], "write_held")

    def test_explicit_boot_gate_evidence_is_not_permission(self):
        rows = self.rows(gate=True)
        self.assertEqual(rows["world.observe"]["readiness"], "boot_evidence_available")
        self.assertEqual(rows["world.observe"]["permission"], "not_evaluated")
        self.assertEqual(rows["master.runs"]["readiness"], "disabled")
        self.assertEqual(rows["master.runs"]["permission"], "denied")

    def test_missing_storage_and_unverified_schema_remain_distinct(self):
        for storage in ("missing", "invalid_or_unavailable", "unknown", "not_configured"):
            with self.subTest(storage=storage):
                self.assertEqual(self.rows(storage=storage)["world.state"]["readiness"], "dependency_unavailable")
        self.assertEqual(self.rows(schema="unknown")["world.state"]["readiness"], "unverified")
        self.assertEqual(self.rows(gate=False)["world.state"]["readiness"], "boot_evidence_available")

    def test_wiring_and_permission_distinct_in_each_profile(self):
        for profile in ENTRYPOINTS:
            with self.subTest(profile=profile):
                rows = self.rows(profile=profile, gate=False)
                self.assertEqual(rows["world.state"]["availability"], "not_wired" if profile == "server" else "wired")
                self.assertEqual(rows["world.state"]["permission"], "not_evaluated")
                self.assertEqual(rows["master.runs"]["availability"], "retired")

    def test_external_evidence_passthrough_not_authority(self):
        result = self.report(gate=False)
        self.assertEqual(result["external_service_evidence"], [
            {"id": "fixture-service", "kind": "native_service", "health": "healthy",
             "evidence": "synthetic_fixture", "freshness": "current"}])
        self.assertEqual(next(r for r in result["items"] if r["capability_id"] == "world.observe")["readiness"], "write_held")
        self.assertFalse(result["grants_authority"])

    def test_native_route_is_read_only_projection_source(self):
        tree = ast.parse((ROOT / "server.py").read_text())
        route = next(n for n in ast.walk(tree) if isinstance(n, ast.If)
                     and ast.unparse(n.test) == "u.path == HEALTH_MATRIX_PATH")
        self.assertIn("capability_health(self.runtime_entrypoint, STATE_DIR, self._boot_snapshot())",
                      ast.unparse(route))
        self.assertIn("self.json(200,", ast.unparse(route))


if __name__ == "__main__":
    unittest.main()
