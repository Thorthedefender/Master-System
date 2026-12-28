"""PR37-462 bounded topology derived cache, never drop graph constraints."""
import unittest
from unittest.mock import patch
from services.system import msc_master_topology as topology


def fixture(count=20,revision="r01",long_names=False):
    ids=[f"fixture-{i:03d}-"+("a"*70 if long_names else "x"*20) for i in range(count)]
    nodes=[{"id":key,"kind":"native_service","configured":True,"health":"unhealthy",
             "reachability":"reachable","blocked_reason":"unhealthy","source_revision":revision,
             "freshness":"current","evidence_age_seconds":1,"unrelated":"not retained synthetic marker"} for key in ids]
    edges=[{"dependent":ids[i],"dependency":ids[i-1],"kind":"fixture","source":"fixture"} for i in range(1,count)]
    return nodes,edges


class TopologyCacheCapacityTests(unittest.TestCase):
    def setUp(self):
        with topology._DERIVED_LOCK:
            topology._DERIVED_CACHE.clear()

    def test_byte_budget_evicts_lru_before_count_limit_and_recomputes_complete_graph(self):
        graph,_=topology._derived_topology(*fixture())
        first_cost=next(iter(topology._DERIVED_CACHE.values()))[1]
        with topology._DERIVED_LOCK:
            topology._DERIVED_CACHE.clear()
        with patch.object(topology,"MAX_DERIVED_CACHE_BYTES",first_cost*2):
            for rev in ("r01","r02","r03"):
                value,_=topology._derived_topology(*fixture(revision=rev))
                self.assertEqual(len(value["nodes"]),20)
                self.assertEqual(len(value["concerns"]),20)
            self.assertEqual(len(topology._DERIVED_CACHE),2)
            used=sum(entry[1] for entry in topology._DERIVED_CACHE.values())
            self.assertLessEqual(used,first_cost*2)
            reread,reused=topology._derived_topology(*fixture(revision="r01"))
            self.assertFalse(reused)
            self.assertEqual(reread,graph)
            print("Topology cache fixture:",len(topology._DERIVED_CACHE),"entries,",used,"of",first_cost*2,"encoded bytes")

    def test_large_full_projection_bypasses_retention_not_graph_rows_or_concerns(self):
        rows,edges=fixture(count=80,long_names=True)
        exact=topology.dependency_graph(rows,edges)
        # The complete concern reachability lists are too large for this
        # bounded cache representation; output remains fully available.
        result,reused=topology._derived_topology(rows,edges)
        self.assertFalse(reused)
        self.assertEqual(len(topology._DERIVED_CACHE),0)
        self.assertEqual(result,exact)
        self.assertEqual(len(result["nodes"]),80)
        self.assertEqual(len(result["concerns"]),80)

    def test_retained_projection_excludes_unrelated_source_values_and_age(self):
        rows,edges=fixture()
        first,_=topology._derived_topology(rows,edges)
        self.assertNotIn("not retained synthetic marker",repr(topology._DERIVED_CACHE))
        rows[0]["evidence_age_seconds"]=7
        second,reused=topology._derived_topology(rows,edges)
        self.assertTrue(reused)
        self.assertEqual(second["nodes"][0]["evidence_age_seconds"],7)
        self.assertEqual(second["concerns"],first["concerns"])

    def test_count_limit_also_applies_when_encoded_capacity_abundant(self):
        with patch.object(topology,"MAX_DERIVED_CACHE_BYTES",10**8):
            for n in range(topology.MAX_DERIVED_CACHE+3):
                topology._derived_topology(*fixture(count=4,revision=f"r{n:02d}"))
        self.assertEqual(len(topology._DERIVED_CACHE),topology.MAX_DERIVED_CACHE)
