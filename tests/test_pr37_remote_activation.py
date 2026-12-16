import pathlib
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]/"deploy"/"unraid"

class RemoteActivationTests(unittest.TestCase):
    def test_remote_activation_does_not_rebuild_core(self):
        text=(ROOT/"private-remote-enable.sh").read_text()
        self.assertIn("up -d --no-deps --no-build --force-recreate msc-remote-access msc-private-edge",text)
        self.assertNotIn("up -d --build",text)
        self.assertNotIn(" down",text)
        self.assertIn("stop msc-private-edge msc-remote-access",text)

    def test_requires_running_connector_private_boundary(self):
        text=(ROOT/"private-remote-enable.sh").read_text()
        self.assertIn('m.get("remote_transport")=="private-overlay"',text)
        self.assertIn('m.get("remote_enrollment_allowed") is False',text)
        self.assertLess(text.index("Running Connector is not private-overlay ready"),text.index("up -d --no-deps"))

    def test_private_readiness_listener_loopback_only(self):
        text=(ROOT/"compose.yml").read_text()
        self.assertIn('TS_LOCAL_ADDR_PORT: "127.0.0.1:9002"',text)
        self.assertIn("http://127.0.0.1:9002/readyz",text)
        self.assertIn("http://127.0.0.1:9002/readyz",(ROOT/"private-remote-check.sh").read_text())

    def test_no_implicit_public_or_partial_stack_activation(self):
        text=(ROOT/"private-remote-enable.sh").read_text()
        self.assertIn("Public edge is running",text)
        self.assertIn("Partial remote stack",text)
        self.assertIn("Remote enrollment must be disabled",text)
        self.assertIn("exec timeout 20 bash private-remote-check.sh",text)

    def test_https_url_printed_only_after_boundary_checks(self):
        text=(ROOT/"private-remote-check.sh").read_text()
        self.assertIn('host!=sys.argv[1]+":443"',text)
        self.assertGreater(text.index("Private MSC URL:"),text.index("Private gateway and connector boundary checks passed."))
        self.assertIn("timeout 20 bash private-remote-check.sh",(ROOT/"private-remote-enable.sh").read_text())
