import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import server_runtime


ROOT = Path(__file__).resolve().parents[1]


class PortableDeploymentTests(unittest.TestCase):
    def test_tailscale_mode_remains_private_optional_overlay(self):
        with patch.dict(os.environ, {
            "MSC_DEPLOYMENT_HOST": "unraid",
            "MSC_REMOTE_ACCESS_MODE": "tailscale",
            "MSC_REMOTE_HOSTNAME": "msc-control",
            "MSC_REMOTE_ACCESS_URL": "https://msc-control.example.ts.net/msc",
            "MSC_REMOTE_PUBLIC": "true",
        }, clear=False):
            state = server_runtime.remote_status()
        self.assertEqual(state["stable_entrypoint"], "/msc")
        self.assertTrue(state["remote"]["configured"])
        self.assertTrue(state["remote"]["private_overlay_required"])
        self.assertFalse(state["remote"]["public_exposure"])
        self.assertFalse(state["safety"]["router_port_forward_required"])
        self.assertFalse(state["safety"]["docker_socket_exposed_to_master"])

    def test_secure_connector_mode_reports_only_edge_as_public(self):
        with patch.dict(os.environ, {
            "MSC_DEPLOYMENT_HOST": "unraid",
            "MSC_REMOTE_ACCESS_MODE": "secure-connector",
            "MSC_REMOTE_HOSTNAME": "msc.example.com",
            "MSC_REMOTE_ACCESS_URL": "https://msc.example.com/msc",
            "MSC_REMOTE_PUBLIC": "true",
            "MSC_CONNECTOR_INTERNAL_URL": "http://msc-secure-connector:8443",
        }, clear=False):
            state = server_runtime.remote_status()
        self.assertTrue(state["remote"]["public_exposure"])
        self.assertEqual(state["remote"]["public_component"], "secure-connector-edge")
        self.assertTrue(state["remote"]["device_bound_authentication"])
        self.assertTrue(state["safety"]["router_port_forward_required"])
        self.assertFalse(state["safety"]["master_publicly_exposed"])
        self.assertFalse(state["safety"]["device_private_keys_stored_by_master"])
        self.assertFalse(state["safety"]["connector_database_opened_by_master"])

    def test_optional_tailscale_serve_still_routes_through_connector(self):
        config = json.loads((ROOT / "deploy" / "unraid" / "tailscale" / "serve.json").read_text(encoding="utf-8"))
        self.assertIn("443", config["TCP"])
        self.assertTrue(config["TCP"]["443"]["HTTPS"])
        key = "${TS_CERT_DOMAIN}:443"
        self.assertEqual(config["Web"][key]["Handlers"]["/"]["Proxy"], "http://msc-secure-connector:8443")
        self.assertFalse(config["AllowFunnel"][key])

    def test_unraid_compose_keeps_core_private_and_connector_at_edge(self):
        text = (ROOT / "deploy" / "unraid" / "compose.yml").read_text(encoding="utf-8")
        self.assertNotIn("/var/run/docker.sock", text)
        self.assertIn("msc-secure-connector:", text)
        self.assertIn("docker/msc-connector/Dockerfile", text)
        self.assertIn('profiles: ["public-edge"]', text)
        self.assertIn('profiles: ["remote"]', text)
        self.assertIn('MSC_CONNECTOR_MASTER_URL: "http://master-system:8000"', text)
        self.assertIn('published: "${MSC_LAN_PORT:-8010}"', text)
        self.assertIn('MSC_CONNECTOR_INTERNAL_TOKEN: "${MSC_CONNECTOR_INTERNAL_TOKEN}"', text)

    def test_caddy_public_edge_proxies_only_connector(self):
        text = (ROOT / "deploy" / "unraid" / "caddy" / "Caddyfile").read_text(encoding="utf-8")
        self.assertIn("reverse_proxy msc-secure-connector:8443", text)
        self.assertNotIn("master-system:8000", text)

    def test_dockerfile_runs_portable_runtime(self):
        text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn('CMD ["python","server_runtime.py"]', text)


if __name__ == "__main__":
    unittest.main()
