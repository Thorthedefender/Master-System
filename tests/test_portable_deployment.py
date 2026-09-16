import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import server_runtime


ROOT = Path(__file__).resolve().parents[1]


class PortableDeploymentTests(unittest.TestCase):
    def test_remote_status_never_reports_public_exposure(self):
        with patch.dict(os.environ, {
            "MSC_DEPLOYMENT_HOST": "unraid",
            "MSC_REMOTE_ACCESS_MODE": "tailscale",
            "MSC_REMOTE_HOSTNAME": "msc-control",
            "MSC_REMOTE_ACCESS_URL": "https://msc-control.example.ts.net/msc",
            "MSC_REMOTE_PUBLIC": "true",
        }, clear=False):
            state = server_runtime.remote_status()
        self.assertEqual(state["stable_entrypoint"], "/msc")
        self.assertEqual(state["deployment_host"], "unraid")
        self.assertTrue(state["remote"]["configured"])
        self.assertFalse(state["remote"]["public_exposure"])
        self.assertTrue(state["remote"]["public_exposure_requested_but_blocked"])
        self.assertFalse(state["safety"]["router_port_forward_required"])
        self.assertFalse(state["safety"]["docker_socket_exposed_to_master"])
        self.assertFalse(state["safety"]["connector_exposed"])

    def test_tailscale_serve_config_disables_funnel(self):
        config = json.loads((ROOT / "deploy" / "unraid" / "tailscale" / "serve.json").read_text(encoding="utf-8"))
        self.assertIn("443", config["TCP"])
        self.assertTrue(config["TCP"]["443"]["HTTPS"])
        key = "${TS_CERT_DOMAIN}:443"
        self.assertEqual(config["Web"][key]["Handlers"]["/"]["Proxy"], "http://master-system:8000")
        self.assertFalse(config["AllowFunnel"][key])

    def test_unraid_compose_does_not_mount_docker_socket(self):
        text = (ROOT / "deploy" / "unraid" / "compose.yml").read_text(encoding="utf-8")
        self.assertNotIn("/var/run/docker.sock", text)
        self.assertIn("profiles: [\"remote\"]", text)
        self.assertIn("TS_USERSPACE: \"true\"", text)
        self.assertIn("MSC_REMOTE_PUBLIC: \"false\"", text)

    def test_dockerfile_runs_portable_runtime(self):
        text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn('CMD ["python","server_runtime.py"]', text)


if __name__ == "__main__":
    unittest.main()
