"""Synthetic inventory and graph evidence; no external probe or discovery."""
import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch

from services.system.msc_master_inventory import ProbeCache, component_inventory
from services.system.msc_master_topology import dependency_graph, topology_report
from services.system.msc_master_ownership import ENTRYPOINTS, STORES

ROOT = Path(__file__).resolve().parents[1]
OFF = {"MASTER_INGEST_URL": "", "MASTER_SANDBOX_URL": "",
       "MSC_CONNECTOR_INTERNAL_URL": ""}


class InventoryClosureTests(unittest.TestCase):
    def test_every_profile_has_explicit_store_and_placeholder_declarations(self):
        with TemporaryDirectory() as tmp, patch(
                "services.system.msc_master_inventory._CACHE.observe",
                side_effect=AssertionError("native probe forbidden")):
            for index, profile in enumerate(ENTRYPOINTS):
                report = component_inventory(profile, tmp, environ=OFF)
                rows = {r["id"]: r for r in report["components"]}
                self.assertEqual(len(rows), len(report["components"]))
                for i, owner in enumerate(ENTRYPOINTS):
                    for name in STORES[owner]:
                        self.assertEqual(rows[name]["configured"], i <= index)
                        self.assertEqual(rows[name]["storage"], "missing" if i <= index else "not_configured")
                        self.assertEqual(rows[name]["health"], "unknown")
                self.assertFalse(rows["ai-lab-future"]["implemented"])
                self.assertFalse(rows["ai-master-future"]["configured"])
                self.assertFalse(report["host_acceptance_verified"])
                self.assertFalse(report["grants_authority"])

    def test_injected_observation_is_never_native_evidence(self):
        result = threading.Event()
        def fake(_):
            result.set()
            return "reachable", "healthy"
        cache = ProbeCache(fake, lambda: 0)
        self.assertEqual(cache.observe("msc-ingest-node", "fixture-A")["health"], "unknown")
        self.assertTrue(result.wait(1))
        deadline = time.monotonic() + 1
        while cache.observe("msc-ingest-node", "fixture-A")["health"] == "unknown":
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.001)
        row = cache.observe("msc-ingest-node", "fixture-A")
        self.assertEqual(row["evidence"], "injected_probe")
        self.assertEqual(row["freshness"], "current")
        self.assertEqual(row["health"], "healthy")
        with self.assertRaises(ValueError):
            ProbeCache(fake, evidence_source="native_health_http")

    def test_expired_or_backward_clock_evidence_cannot_display_current(self):
        for now in (-1, 30):
            clock = [0]
            cache = ProbeCache(lambda _: ("unreachable", "unknown"), lambda: clock[0])
            # Seed only a completed synthetic receipt; block background thread startup.
            cache.results["msc-ingest-node"] = ("fixture-A", 0, "reachable", "healthy",
                {"status": "unknown"}, "2020-01-01T00:00:00Z", "fixture:1")
            clock[0] = now
            with patch("services.system.msc_master_inventory.threading.Thread.start",
                       side_effect=RuntimeError("fixture refresh unavailable")):
                row = cache.observe("msc-ingest-node", "fixture-A")
                self.assertEqual(row["freshness"], "stale")
                self.assertEqual(row["health"], "unknown")
                self.assertEqual(row["reachability"], "unknown")
                self.assertEqual(row["last_observed_health"], "healthy")
                changed = cache.observe("msc-ingest-node", "fixture-B")
                self.assertEqual(changed["freshness"], "pending")
                self.assertIsNone(changed["last_observation_at"])
                self.assertIsNone(changed["source_revision"])

    def test_native_inventory_source_route_is_projection_only(self):
        tree = ast.parse((ROOT / "server.py").read_text())
        route = next(n for n in ast.walk(tree) if isinstance(n, ast.If)
                     and ast.unparse(n.test) == "u.path == INVENTORY_PATH")
        self.assertIn("component_inventory(", ast.unparse(route))
        self.assertIn("self.json(200,", ast.unparse(route))


class TopologyClosureTests(unittest.TestCase):
    @staticmethod
    def node(id_, **fields):
        return {"id": id_, "kind": "fixture", "configured": True, "health": "unknown", **fields}

    def test_bounds_include_auto_added_missing_nodes_and_edge_count(self):
        rows = [self.node(str(i)) for i in range(128)]
        with self.assertRaisesRegex(ValueError, "bounds"):
            dependency_graph(rows, [{"dependent": "0", "dependency": "extra"}])
        with self.assertRaisesRegex(ValueError, "bounds"):
            dependency_graph(rows[:1], [{"dependent": "0", "dependency": "0"}]*257)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            dependency_graph([rows[0], rows[0]], [])

    def test_disconnected_cycle_and_impact_do_not_mix(self):
        rows = [self.node(x) for x in ("a", "b", "c", "d", "e")]
        rows[1]["health"] = "unhealthy"
        rows[4]["reachability"] = "disabled"
        edges = [{"dependent": a, "dependency": b} for a,b in
                 (("a","b"),("b","a"),("c","a"),("d","e"))]
        report = dependency_graph(rows, edges)
        self.assertEqual(report["cycle_nodes"], ["a","b"])
        concerns = {r["node"]:r for r in report["concerns"]}
        self.assertEqual(concerns["b"]["potential_dependents"], ["a","c"])
        self.assertEqual(concerns["e"]["potential_dependents"], ["d"])
        self.assertTrue(report["impact_is_potential_not_observed"])

    def test_injected_and_stale_service_health_remain_unknown(self):
        rows = [{"id": "fixture-peer", "kind": "native_service", "configured": True,
                 "health": "healthy", "reachability": "reachable", "evidence": "synthetic_fixture",
                 "freshness": "current", "evidence_age_seconds": 0, "freshness_ttl_seconds": 30,
                 "source_revision": "fixture:1", "last_observation_at": "2020-01-01T00:00:00Z"},
                {"id": "fixture-stale", "kind": "native_service", "configured": True,
                 "health": "healthy", "reachability": "reachable", "evidence": "stale_or_pending",
                 "freshness": "stale"}]
        with patch("services.system.msc_master_topology.component_inventory", return_value={"components": rows}):
            result = topology_report("server", ".")
        nodes = {r["id"]:r for r in result["nodes"]}
        for key in ("fixture-peer","fixture-stale"):
            self.assertFalse(nodes[key]["health_current"])
            self.assertEqual(nodes[key]["health"], "unknown")
            self.assertEqual(nodes[key]["reachability"], "unknown")
        self.assertFalse(result["live_network_discovery"])
        self.assertFalse(result["grants_authority"])
        self.assertFalse(result["global_health_verified"])

    def test_native_topology_source_route_stays_read_only(self):
        tree = ast.parse((ROOT / "server.py").read_text())
        route = next(n for n in ast.walk(tree) if isinstance(n, ast.If)
                     and ast.unparse(n.test) == "u.path == TOPOLOGY_PATH")
        self.assertIn("topology_report(", ast.unparse(route))
        self.assertIn("self.json(200,", ast.unparse(route))


if __name__ == "__main__":
    unittest.main()
