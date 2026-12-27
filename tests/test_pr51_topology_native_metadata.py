"""PR37-039 native topology evidence metadata fixture, no peer probes."""
import json
import unittest
from unittest.mock import patch
from services.system.msc_master_topology import topology_report


class TopologyNativeMetadataTests(unittest.TestCase):
    def fixture(self, **overrides):
        return {"id":"fixture-peer", "kind":"native_service", "configured":True,
                "health":"healthy", "reachability":"reachable", "evidence":"native_health_http",
                "freshness":"current", "evidence_age_seconds":1, "freshness_ttl_seconds":30,
                "source_revision":"fixture:1", "last_observation_at":"2026-01-01T00:00:00Z", **overrides}

    def project(self, row):
        # Explicitly inject an in-memory inventory response; this is not actual
        # native HTTP evidence or owner/host acceptance.
        with patch("services.system.msc_master_topology.component_inventory", return_value={"components":[row]}):
            result=topology_report("server", ".")
        self.assertFalse(result["global_health_verified"])
        self.assertFalse(result["host_acceptance_verified"])
        return next(n for n in result["nodes"] if n["id"]=="fixture-peer")

    def test_valid_shape_current_and_invalid_metadata_held(self):
        self.assertTrue(self.project(self.fixture())["health_current"])
        for bad in ({"source_revision":True},{"source_revision":" "},{"source_revision":"a"*129},
                    {"last_observation_at":"invalid"},{"last_observation_at":"2026-01-01T00:00:00"},
                    {"freshness_ttl_seconds":float("inf")},{"freshness_ttl_seconds":10**1000},
                    {"evidence_age_seconds":float("nan")},{"evidence_age_seconds":30}):
            with self.subTest(bad=bad):
                row=self.project(self.fixture(**bad))
                self.assertFalse(row["health_current"])
                self.assertEqual(row["health"],"unknown")
                self.assertEqual(row["reachability"],"unknown")
                self.assertEqual(row["freshness"],"unverified")
                self.assertEqual(row["blocked_reason"],"invalid_observation_metadata")
                self.assertIsNone(row["evidence_age_seconds"])
                self.assertIsNone(row["source_revision"])
                json.dumps(row, allow_nan=False)

    def test_stale_or_injected_never_current(self):
        for bad in ({"freshness":"stale"},{"evidence":"synthetic_fixture"}):
            row=self.project(self.fixture(**bad))
            self.assertFalse(row["health_current"])
            self.assertEqual(row["health"],"unknown")
            self.assertEqual(row["reachability"],"unknown")
