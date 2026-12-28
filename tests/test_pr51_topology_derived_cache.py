"""PR37-479 bounded structural cache; every source observation remains fresh."""
import unittest
from unittest.mock import patch
from services.system import msc_master_topology as topology


class TopologyDerivedCacheTests(unittest.TestCase):
    def setUp(self):
        with topology._DERIVED_LOCK:
            topology._DERIVED_CACHE.clear()

    def fixture(self,revision="fixture:1",age=1,freshness="current"):
        return {"components":[{"id":"fixture-peer","kind":"native_service","configured":True,
            "health":"healthy","reachability":"reachable","evidence":"native_health_http",
            "freshness":freshness,"source_revision":revision,"last_observation_at":"2026-01-01T00:00:00Z",
            "evidence_age_seconds":age,"freshness_ttl_seconds":30}]}

    def project(self,**kwargs):
        # Deliberately synthetic injected projection; no peer requests or
        # native health attestation, no host acceptance.
        with patch.object(topology,"component_inventory",return_value=self.fixture(**kwargs)):
            return topology.topology_report("server",".")

    def test_unchanged_revision_reuses_only_structure_new_age_observed(self):
        with patch.object(topology,"dependency_graph",wraps=topology.dependency_graph) as derive:
            first=self.project(age=1)
            second=self.project(age=2)
            self.assertEqual(derive.call_count,1)
        self.assertFalse(first["derived_projection_cache_reused"])
        self.assertTrue(second["derived_projection_cache_reused"])
        peer=next(row for row in second["nodes"] if row["id"]=="fixture-peer")
        self.assertEqual(peer["evidence_age_seconds"],2)
        self.assertFalse(second["global_health_verified"])
        self.assertFalse(second["grants_authority"])

    def test_revision_or_stale_state_invalidates_projection(self):
        self.project()
        changed=self.project(revision="fixture:2")
        self.assertFalse(changed["derived_projection_cache_reused"])
        stale=self.project(revision="fixture:2",freshness="stale")
        self.assertFalse(stale["derived_projection_cache_reused"])
        node=next(row for row in stale["nodes"] if row["id"]=="fixture-peer")
        self.assertFalse(node["health_current"])
        self.assertEqual(node["health"],"unknown")

    def test_cache_bounded_and_results_detached(self):
        original=self.project()
        original["cycle_nodes"].append("fixture-mutant")
        cached=self.project()
        self.assertNotIn("fixture-mutant",cached["cycle_nodes"])
        for i in range(topology.MAX_DERIVED_CACHE+1):
            self.project(revision=f"fixture:{i+10}")
        self.assertEqual(len(topology._DERIVED_CACHE),topology.MAX_DERIVED_CACHE)
        self.assertFalse(self.project()["derived_projection_cache_reused"])

    def test_unrevisioned_current_projection_bypasses_cache(self):
        for missing in (None,""," "):
            rows=self.fixture(revision=missing)["components"]
            first,reused=topology._derived_topology(rows,[])
            self.assertFalse(reused)
            second,reused=topology._derived_topology(rows,[])
            self.assertFalse(reused)
            self.assertEqual(first,second)
        self.assertEqual(len(topology._DERIVED_CACHE),0)

    def test_returned_node_mutation_does_not_modify_source_observation(self):
        rows=self.fixture()["components"]
        first,_=topology._derived_topology(rows,[])
        first["nodes"][0]["health"]="unhealthy"
        self.assertEqual(rows[0]["health"],"healthy")
        second,reused=topology._derived_topology(rows,[])
        self.assertTrue(reused)
        self.assertEqual(second["nodes"][0]["health"],"healthy")

    def test_declared_edge_change_invalidates_even_with_same_observations(self):
        rows=self.fixture()["components"]
        first,_=topology._derived_topology(rows,[])
        edges=[{"dependent":"fixture-peer","dependency":"missing-fixture",
                "kind":"fixture","source":"fixture"}]
        second,reused=topology._derived_topology(rows,edges)
        self.assertFalse(reused)
        self.assertNotEqual(first["concerns"],second["concerns"])
        self.assertEqual(second,topology.dependency_graph(rows,edges))
