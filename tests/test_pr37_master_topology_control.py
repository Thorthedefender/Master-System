import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from services.system.msc_master_inventory import ProbeCache
from services.system.msc_master_topology import topology_report


class TopologyControlTests(unittest.TestCase):
    def test_stale_probe_keeps_history_but_not_current_health(self):
        clock=[0.]
        cache=ProbeCache(lambda _:("reachable","healthy"),lambda:clock[0])
        name="msc-ingest-node"
        with cache.lock:
            cache.results[name]=("http://fixture",0.,"reachable","healthy",{},"2026-01-01T00:00:00+00:00","fixture:1")
            cache.pending.add(name)
        self.assertEqual(cache.observe(name,"http://fixture")["health"],"healthy")
        clock[0]=31.
        row=cache.observe(name,"http://fixture")
        self.assertEqual(row["freshness"],"stale")
        self.assertEqual(row["health"],"unknown")
        self.assertEqual(row["last_observed_health"],"healthy")
        self.assertEqual(row["source_revision"],"fixture:1")
        self.assertEqual(row["evidence_age_seconds"],31.)
        changed=cache.observe(name,"http://changed")
        self.assertIsNone(changed["source_revision"])
        self.assertIsNone(changed["last_observation_at"])

    def test_fixture_health_not_native_health(self):
        with tempfile.TemporaryDirectory() as root:
            cache=ProbeCache(lambda _:("reachable","healthy"),lambda:1.)
            with cache.lock:
                cache.results["msc-ingest-node"]=("http://fixture",1.,"reachable","healthy",{},"2026-01-01T00:00:00+00:00","fixture:1")
            report=topology_report("server_integrated",root,environ={"MASTER_INGEST_URL":"http://fixture","MASTER_SANDBOX_URL":""},cache=cache)
            row=next(n for n in report["nodes"] if n["id"]=="msc-ingest-node")
            self.assertFalse(row["health_current"])
            self.assertEqual(row["health"],"unknown")
            self.assertFalse(report["global_health_verified"])

    def test_native_fresh_and_stale_evidence_distinct(self):
        node={"id":"msc-ingest-node","kind":"native_service","configured":True,"implemented":True,
              "reachability":"reachable","health":"healthy","evidence":"native_health_http",
              "freshness":"current","evidence_age_seconds":1.,"freshness_ttl_seconds":30,
              "source_revision":"process:1","last_observation_at":"2026-01-01T00:00:00+00:00"}
        with patch("services.system.msc_master_topology.component_inventory",return_value={"components":[node]}):
            report=topology_report("server_integrated",".")
            row=next(n for n in report["nodes"] if n["id"]=="msc-ingest-node")
            self.assertTrue(row["health_current"])
            self.assertEqual(row["health"],"healthy")
        node.update(freshness="stale",evidence_age_seconds=31.,health="healthy")
        with patch("services.system.msc_master_topology.component_inventory",return_value={"components":[node]}):
            report=topology_report("server_integrated",".")
            row=next(n for n in report["nodes"] if n["id"]=="msc-ingest-node")
            self.assertFalse(row["health_current"])
            self.assertEqual(row["health"],"unknown")
            self.assertEqual(row["blocked_reason"],"stale_observation")
