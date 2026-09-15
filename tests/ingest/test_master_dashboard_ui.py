import json
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


class MasterDashboardUiTests(unittest.TestCase):
    def test_dashboard_surface_is_wired_to_integrated_runtime(self):
        page = (REPO_ROOT / "apps/master-system/web/routes/master/dashboard/index.html").read_text(encoding="utf-8")
        client = (REPO_ROOT / "apps/master-system/web/assets/dashboard.js").read_text(encoding="utf-8")
        server = (REPO_ROOT / "server_integrated.py").read_text(encoding="utf-8")

        self.assertIn('data-route="/master/dashboard"', page)
        self.assertIn('/assets/dashboard.js', page)
        self.assertIn('id="node-master"', page)
        self.assertIn('id="node-ingest"', page)
        self.assertIn('id="node-connector"', page)
        self.assertIn("/api/master/status", client)
        self.assertIn("/api/ingest/summary", client)
        self.assertIn("/api/ingest/adapters", client)
        self.assertIn("/api/ingest/deliveries", client)
        self.assertIn('route == "/master/dashboard"', server)
        self.assertIn("DASHBOARD_PAGE", server)

    def test_dashboard_contract_marks_live_inputs_and_connector_pause(self):
        contract_path = REPO_ROOT / "apps/master-system/route-contracts/dashboard-route.json"
        contract = json.loads(contract_path.read_text(encoding="utf-8"))

        self.assertEqual(contract["route"], "/master/dashboard")
        self.assertEqual(contract["status"], "implemented")
        self.assertEqual(contract["page_role"], "functional live operational dashboard")
        self.assertEqual(contract["service_states"]["node_connector"], "explicitly paused; not probed by this slice")
        self.assertIn("scan ingest drop", contract["interactions"])
        self.assertIn("Ingest delivery receipts", contract["live_inputs"])

    def test_dashboard_client_has_no_connector_api_calls(self):
        client = (REPO_ROOT / "apps/master-system/web/assets/dashboard.js").read_text(encoding="utf-8").lower()
        self.assertNotIn("/api/connector", client)
        self.assertNotIn("node-connector:8443", client)


if __name__ == "__main__":
    unittest.main()
