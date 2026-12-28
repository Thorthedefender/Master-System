import tempfile
import unittest

from services.system.msc_master_topology import dependency_graph, topology_report


class MasterTopologyTests(unittest.TestCase):
    def test_cycle_missing_and_unhealthy_impact(self):
        rows = [{"id": "a", "kind": "service", "configured": True, "health": "unknown"},
                {"id": "b", "kind": "service", "configured": True, "health": "unhealthy"}]
        edges = [{"dependent": a, "dependency": b} for a, b in
                 (("a", "b"), ("b", "a"), ("b", "missing"))]
        graph = dependency_graph(rows, edges)
        self.assertEqual(graph["cycle_nodes"], ["a", "b"])
        concerns = {row["node"]: row for row in graph["concerns"]}
        self.assertEqual(concerns["missing"]["potential_dependents"], ["a", "b"])
        self.assertEqual(concerns["b"]["reason"], "unhealthy")
        self.assertEqual(concerns["b"]["potential_dependents"], ["a"])
        self.assertTrue(graph["impact_is_potential_not_observed"])

    def test_bounded_graph(self):
        with self.assertRaisesRegex(ValueError, "bounds"):
            dependency_graph([{"id": str(i)} for i in range(129)], [])

    def test_profile_and_disabled_dependency(self):
        with tempfile.TemporaryDirectory() as root:
            env = {"MASTER_INGEST_URL": "", "MASTER_SANDBOX_URL": "",
                   "MSC_CONNECTOR_INTERNAL_URL": ""}
            graph = topology_report("server_runtime", root, environ=env)
            self.assertFalse(graph["grants_authority"])
            self.assertFalse(graph["complete_project_topology"])
            self.assertIn("master-system", graph["cycle_nodes"])
            concerns = {row["node"]: row for row in graph["concerns"]}
            self.assertEqual(concerns["msc-ingest-node"]["reason"], "disabled")
            self.assertIn("master-system", concerns["msc-ingest-node"]["potential_dependents"])
            self.assertEqual(concerns["master.db"]["reason"], "missing")
            base = topology_report("server", root, environ=env)
            self.assertEqual(base["cycle_nodes"], [])
            self.assertEqual(len(base["edges"]), 1)
