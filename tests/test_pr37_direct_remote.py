import os
import pathlib
import subprocess
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]/"deploy"/"unraid"

class DirectRemoteTests(unittest.TestCase):
    def config(self, **overrides):
        env={**os.environ,"MSC_REMOTE_ACCESS_MODE":"direct-https","MSC_REMOTE_PUBLIC":"true",
             "MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT":"false","MSC_PUBLIC_HOSTNAME":"msc.owner-domain.com",
             "MSC_REMOTE_HOSTNAME":"msc.owner-domain.com","MSC_REMOTE_ACCESS_URL":"https://msc.owner-domain.com/msc",
             "MSC_PUBLIC_HTTP_PORT":"18080","MSC_PUBLIC_HTTPS_PORT":"18443","MSC_LAN_PORT":"8010",**overrides}
        return subprocess.run(["bash","-c",'source ./direct-common.sh; direct_config'],cwd=ROOT,env=env,capture_output=True).returncode

    def test_direct_config_accepts_high_host_ports(self):
        self.assertEqual(self.config(),0)

    def test_public_opt_in_and_no_remote_enrollment(self):
        self.assertNotEqual(self.config(MSC_REMOTE_PUBLIC="false"),0)
        self.assertNotEqual(self.config(MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT="true"),0)

    def test_wrong_mode_invalid_dns_and_insecure_url(self):
        for settings in ({"MSC_REMOTE_ACCESS_MODE":"tailscale"},{"MSC_PUBLIC_HOSTNAME":"msc.example.com"},
                         {"MSC_PUBLIC_HOSTNAME":"msc.bad/route"},{"MSC_REMOTE_ACCESS_URL":"http://msc.owner-domain.com/msc"}):
            self.assertNotEqual(self.config(**settings),0)

    def test_protected_and_invalid_port_rejected(self):
        for port in ("8010","8000","8443","8085","8090","0","65536","018080","18080"):
            self.assertNotEqual(self.config(MSC_PUBLIC_HTTPS_PORT=port),0)

    def test_activation_only_starts_direct_edge(self):
        s=(ROOT/"remote-enable.sh").read_text()
        self.assertIn("up -d --no-deps --no-build msc-public-edge",s)
        self.assertIn("stop msc-public-edge",s)
        self.assertNotIn("up -d --build",s)
        self.assertIn("direct_no_overlay",s)

    def test_diagnostic_requires_tls_and_auth_boundary(self):
        s=(ROOT/"remote-check.sh").read_text()
        self.assertIn("--proto '=https'",s)
        self.assertIn("--connect-to",s)
        self.assertNotIn("--insecure",s)
        self.assertIn("/msc:401",s)
        self.assertIn("/internal/status:404",s)
        self.assertIn("Remote enrollment denial not verified",s)

    def test_remote_bootstrap_selects_direct(self):
        s=(ROOT/"bootstrap.sh").read_text()
        self.assertIn("--remote|--public-edge) ENABLE_PUBLIC_EDGE=true",s)
        self.assertIn("--private-overlay) ENABLE_TAILSCALE=true",s)
        self.assertIn('bash "${SCRIPT_DIR}/remote-enable.sh"',s)
