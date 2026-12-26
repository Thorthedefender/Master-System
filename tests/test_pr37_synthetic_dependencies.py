import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from services.system.msc_master_synthetic_dependencies import synthetic_dependencies
from services.system.msc_master_inventory import ProbeCache


class SyntheticDependenciesTests(unittest.TestCase):
    def wait_peer(self, fixture, expected):
        deadline = time.monotonic()+2
        while time.monotonic()<deadline:
            row = next(r for r in fixture.inventory()["components"] if r["id"]=="msc-ingest-node")
            if row["health"]==expected and row["evidence"]=="synthetic_fixture":
                return row
            time.sleep(.005)
        self.fail("synthetic probe never completed")

    def test_poisoned_ambient_environment_and_clock(self):
        with tempfile.TemporaryDirectory() as untouched:
            poison = {"MASTER_DATA_DIR": untouched, "MASTER_INGEST_URL":"http://production.invalid",
                      "MSC_CONNECTOR_INTERNAL_URL":"http://production-connector.invalid",
                      "MSC_CONNECTOR_INTERNAL_TOKEN":"production-secret",
                      "MSC_REQUIRE_PERSON_AUTH":"true"}
            with patch.dict(os.environ, poison), patch("urllib.request.build_opener", side_effect=AssertionError("real transport")) as network:
                with synthetic_dependencies("server_runtime") as fixture:
                    root = fixture.root
                    self.assertNotEqual(root, Path(untouched))
                    self.assertEqual(fixture.config.values["MSC_CONNECTOR_INTERNAL_TOKEN"], "")
                    self.assertFalse(fixture.config.values["MSC_REQUIRE_PERSON_AUTH"])
                    fixture.seed_schema()
                    fixture.readiness.start()
                    self.assertTrue(fixture.readiness.allows_local_mutation())
                    self.wait_peer(fixture,"healthy")
                    fixture.set_peer("http://fixture-ingest.invalid","reachable","unhealthy")
                    fixture.advance_clock(31)
                    self.wait_peer(fixture,"unhealthy")
                    self.assertFalse(fixture.readiness_report()["required_dependencies_healthy"])
                    self.assertFalse(fixture.topology()["host_acceptance_verified"])
                    context = fixture.context("cycle").receipt()
                    self.assertFalse(context["principal_authenticated"])
                    self.assertFalse(context["grants_authority"])
                    self.assertTrue(all(".invalid" in call and "production" not in call for call in fixture.calls))
                    network.assert_not_called()
                self.assertFalse(root.exists())
                self.assertEqual(list(Path(untouched).iterdir()), [])
                with self.assertRaises(RuntimeError):
                    fixture.inventory()

    def test_injected_probe_cannot_claim_native_transport(self):
        with self.assertRaises(ValueError):
            ProbeCache(probe=lambda _: ("reachable","healthy"), evidence_source="native_health_http")
